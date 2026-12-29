"""
Validate the committed COT positioning history value by value.

Usage:
    python scripts/validate_cot.py

Compares data/cot/cot_positions.csv (the contracts in config.MARKETS) with:
1. CFTC's annual Disaggregated Futures-and-Options Combined files (cached
   in data/local/cftc/; run scripts/update_cot.py first): every report,
   both ways
2. CFTC's public reporting API (no key): the same report from a second
   source; skipped with a note if the API is unavailable
Then, separately, the hand-maintained workbook (if it is in data/local/),
against its OWN contracts (config.WORKBOOK_CODES: ICE WTI 067411, Brent
Financial 06765J or Brent Last Day 06765T, and the nine shared codes), so
the module's choice of NYMEX WTI and Brent Last Day never counts as a
mismatch:
3. its raw values against the CFTC files
4. brute-force contract identification: every CFTC contract whose open
   interest, longs and shorts all equal the workbook's that week
5. net % OI recomputed in code against the workbook's formula columns and
   its Summary sheet
Ends with data-quality counts and the latest signal for every market.
The workbook is opened read-only through src/core/xlsx_values.py.
"""

import os
import sys
import warnings

import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths
from src.core.loaders import fetch_cftc_api, parse_cftc_report
from src.core.xlsx_values import read_sheets
from src.modules.cot import calculations as calc
from src.modules.cot import config as cfg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from update_cot import cache_path, load_cftc_files

NET_TOLERANCE = 1e-12  # the workbook stores net % OI as a fraction


def cached_report(last_year: int) -> pd.DataFrame:
    """Every contract in the cached annual files (2006 to `last_year`)."""
    files = calc.cftc_files(last_year)
    missing = [f for f in files if not os.path.exists(cache_path(f))]
    if missing:
        sys.exit(f"Missing cached CFTC files {missing}: run scripts/update_cot.py")
    return load_cftc_files(files)


def workbook_frames(path: str) -> tuple[pd.DataFrame, dict]:
    """The workbook's raw sheet as a table (header row 2), and all sheets."""
    warnings.simplefilter("ignore")  # openpyxl warns about the workbook's styles
    sheets = read_sheets(path)
    ws = sheets[cfg.WORKBOOK_RAW_SHEET]
    header = [ws.cell(2, c).value for c in range(1, ws.max_column + 1)]
    header = [h if h is not None else f"_blank{i}" for i, h in enumerate(header)]
    rows = [
        [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
        for r in range(3, ws.max_row + 1)
    ]
    return pd.DataFrame(rows, columns=header), sheets


def check_workbook_contracts(
    wb: pd.DataFrame, report: pd.DataFrame
) -> tuple[dict, dict]:
    """
    Each workbook market-week against its own candidate contracts: a row
    matches if one candidate equals it on all three values. Returns
    (counts, matches per market and code).
    """
    by_key = report.set_index(["Date", "Code"])[cfg.VALUE_COLS]
    compared = mismatched = no_contract = 0
    used: dict[tuple[str, str], int] = {}
    for row in wb.itertuples(index=False):
        values = [getattr(row, c) for c in cfg.VALUE_COLS]
        candidates = [
            c for c in cfg.WORKBOOK_CODES[row.Market] if (row.Date, c) in by_key.index
        ]
        if not candidates:
            no_contract += 1
            continue
        hit = next(
            (c for c in candidates if list(by_key.loc[(row.Date, c)]) == values), None
        )
        compared += len(values)
        if hit is None:
            src = list(by_key.loc[(row.Date, candidates[0])])
            mismatched += sum(a != b for a, b in zip(values, src))
        else:
            used[(row.Market, hit)] = used.get((row.Market, hit), 0) + 1
    counts = {
        "values compared": compared,
        "mismatches": mismatched,
        "no contract": no_contract,
    }
    return counts, used


def check_formulas(wb: pd.DataFrame, sheets: dict) -> tuple[dict, dict]:
    """Net % OI from code vs the per-market formula columns and the Summary sheet."""
    ours = calc.add_ratios(wb).set_index(["Date", "Market"])[cfg.NET_COL] / 100
    compared = bad = 0
    for market in wb["Market"].unique():
        ws = sheets[market]
        for r in range(3, ws.max_row + 1):
            d, net = ws.cell(r, 1).value, ws.cell(r, 5).value
            key = (pd.Timestamp(d), market) if hasattr(d, "year") else None
            if key in ours.index and isinstance(net, int | float):
                compared += 1
                bad += abs(net - ours[key]) > NET_TOLERANCE
    formulas = {"values compared": compared, "mismatches": int(bad)}

    ws = sheets[cfg.WORKBOOK_SUMMARY_SHEET]
    names = {c: ws.cell(3, c).value for c in range(2, ws.max_column + 1)}
    compared = bad = 0
    for r in range(4, ws.max_row + 1):
        d = ws.cell(r, 1).value
        if not hasattr(d, "year"):
            continue
        for c, market in names.items():
            v = ws.cell(r, c).value
            key = (pd.Timestamp(d), market)
            if key in ours.index and isinstance(v, int | float):
                compared += 1
                bad += abs(v - ours[key]) > NET_TOLERANCE
    summary = {"values compared": compared, "mismatches": int(bad)}
    return formulas, summary


def main(argv: list[str] | None = None) -> None:
    stored = calc.load_history()
    last_year = int(stored["Date"].max().year)
    report = cached_report(last_year)
    rows = []

    # 1. stored CSV vs the CFTC annual files
    cftc = calc.from_cftc(report)
    counts, bad = calc.compare_values(stored, cftc, ["Date", "Market"], cfg.VALUE_COLS)
    both = stored.merge(cftc, on=["Date", "Market"], suffixes=("", "_src"))
    code_bad = int((both["Code"] != both["Code_src"]).sum())
    rows.append(
        {
            "Comparison": "Stored CSV vs CFTC annual files",
            **counts,
            "notes": f"contract code differs on {code_bad} rows",
        }
    )
    if len(bad):
        print(bad.head(20).to_string(index=False))

    # 2. stored CSV vs the CFTC API
    codes = list(calc.market_codes())
    try:
        api_raw = fetch_cftc_api(cfg.CFTC_API_URL, codes)
        api = calc.from_cftc(parse_cftc_report(api_raw, cfg.CFTC_FIELDS))
        counts, bad = calc.compare_values(
            stored, api, ["Date", "Market"], cfg.VALUE_COLS
        )
        rows.append({"Comparison": "Stored CSV vs CFTC API", **counts, "notes": ""})
        if len(bad):
            print(bad.head(20).to_string(index=False))
    except (requests.RequestException, ValueError, KeyError) as exc:
        rows.append(
            {"Comparison": "Stored CSV vs CFTC API", "notes": f"skipped: {exc}"}
        )

    # 3-5. the workbook, against its own contracts
    wb_path = paths.local_path(cfg.SOURCE_WORKBOOK)
    identified = None
    if os.path.exists(wb_path):
        raw, sheets = workbook_frames(wb_path)
        wb = calc.parse_workbook(raw)
        counts, used = check_workbook_contracts(wb, report)
        rows.append(
            {
                "Comparison": "Workbook vs CFTC files (workbook's own contracts)",
                "rows compared": len(wb),
                "values compared": counts["values compared"],
                "mismatches": counts["mismatches"],
                "notes": f"rows with no candidate contract {counts['no contract']}; "
                + "; ".join(
                    f"{m} {c}: {n}"
                    for (m, c), n in sorted(used.items())
                    if m in ("Crude Oil WTI", "Crude Oil Brent")
                ),
            }
        )
        identified = calc.identify_contracts(wb, report)
        none = int((identified["Codes"].str.len() == 0).sum())
        multi = int((identified["Codes"].str.len() > 1).sum())
        rows.append(
            {
                "Comparison": "Contract identification (exact OI + longs + shorts)",
                "rows compared": len(identified),
                "values compared": 3 * len(identified),
                "mismatches": none,
                "notes": f"rows with no match {none}; with more than one match {multi}",
            }
        )
        formulas, summary = check_formulas(wb, sheets)
        rows.append(
            {
                "Comparison": "Net % OI: code vs workbook formula columns",
                **formulas,
                "notes": f"tolerance {NET_TOLERANCE:g}",
            }
        )
        rows.append(
            {
                "Comparison": "Net % OI: code vs workbook Summary sheet",
                **summary,
                "notes": f"tolerance {NET_TOLERANCE:g}",
            }
        )
        wb_dates = set(wb["Date"])
        cftc_dates = set(report["Date"])
        rows.append(
            {
                "Comparison": "Workbook report dates found in CFTC files",
                "rows compared": len(wb_dates),
                "mismatches": len(wb_dates - cftc_dates),
                "notes": "",
            }
        )
    else:
        rows.append(
            {"Comparison": "Workbook checks", "notes": f"skipped: {wb_path} not found"}
        )

    cols = [
        "rows compared",
        "values compared",
        "mismatches",
        "only in ours",
        "only in source",
    ]
    table = pd.DataFrame(rows).reindex(columns=["Comparison", *cols, "notes"])
    table[cols] = table[cols].astype("Int64").astype(str).replace("<NA>", "")
    table["notes"] = table["notes"].fillna("")
    print("\nValidation summary")
    print(table.to_string(index=False))

    if identified is not None:
        print("\nContracts identified per workbook market (code: weeks)")
        for market, g in identified.groupby("Market"):
            found = g["Codes"].map(lambda t: "/".join(t) or "none").value_counts()
            print(f"  {market}: " + ", ".join(f"{k}: {v}" for k, v in found.items()))

    print("\nStored contract names (first and last report under each name)")
    names = (
        report[report["Code"].isin(codes)]
        .groupby(["Code", "Name"])["Date"]
        .agg(["min", "max"])
    )
    for (code, name), r in names.sort_values("min").iterrows():
        print(
            f"  {calc.market_codes()[code]:<16} {code}  {r['min']:%Y-%m-%d}..{r['max']:%Y-%m-%d}  {name}"
        )

    print("\nData quality (stored CSV)")
    for k, v in calc.quality_report(stored).items():
        print(f"  {k}: {v}")

    print("\nLatest signal per market")
    print(calc.summary_table(stored).to_string(index=False))


if __name__ == "__main__":
    main()
