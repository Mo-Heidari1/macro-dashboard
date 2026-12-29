"""
Validate the committed UMCSI history cell by cell.

Usage:
    python scripts/validate_umcsi.py [--report <folder>]

Compares data/umcsi/umcsi_history.csv with:
1. UMich's monthly tables (data/local/tbmics.csv, tbmiccice.csv): all three
   series, every month from Jan 1978
2. FRED series UMCSENT: the headline (FRED is held one month behind UMich).
   Needs FRED_API_KEY in the environment or .streamlit/secrets.toml; skipped
   with a note if it is not set
3. the workbook, if it is in data/local/: lists every cell where the stored
   value differs from it (the preliminary readings replaced by UMich finals)

Prints a summary table and the mismatches; with --report, saves both as
CSV.
"""

import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths
from src.core.credentials import MissingSecretError, get_secret
from src.core.loaders import fetch_fred_series
from src.modules.umcsi import calculations as calc
from src.modules.umcsi import config as cfg

TOLERANCE = 0.05  # published to 1 dp


def compare_cells(
    stored: pd.DataFrame, reference: pd.DataFrame, cols: list[str]
) -> pd.DataFrame:
    """
    One row per (month, column) in either frame: Date, column, stored,
    reference, status ("match", "mismatch", "stored only", "reference only").
    Empty cells on both sides are skipped.
    """
    both = stored[["Date", *cols]].merge(
        reference[["Date", *cols]], on="Date", how="outer", suffixes=("_s", "_r")
    )
    rows = []
    for _, r in both.sort_values("Date").iterrows():
        for col in cols:
            s, ref = r[f"{col}_s"], r[f"{col}_r"]
            if pd.isna(s) and pd.isna(ref):
                continue
            if pd.isna(ref):
                status = "stored only"
            elif pd.isna(s):
                status = "reference only"
            else:
                status = "match" if abs(s - ref) < TOLERANCE else "mismatch"
            rows.append(
                {
                    "Date": r["Date"],
                    "column": col,
                    "stored": s,
                    "reference": ref,
                    "status": status,
                }
            )
    return pd.DataFrame(
        rows, columns=["Date", "column", "stored", "reference", "status"]
    )


def summarise(cells: pd.DataFrame, reference: str) -> pd.DataFrame:
    """Counts by column and status, plus the month span compared."""
    out = []
    for col, grp in cells.groupby("column", sort=False):
        counts = grp["status"].value_counts()
        compared = grp[grp["status"].isin(["match", "mismatch"])]
        out.append(
            {
                "reference": reference,
                "series": col,
                "from": f"{compared['Date'].min():%Y-%m}" if len(compared) else "",
                "to": f"{compared['Date'].max():%Y-%m}" if len(compared) else "",
                "compared": len(compared),
                "match": int(counts.get("match", 0)),
                "mismatch": int(counts.get("mismatch", 0)),
                "stored only": int(counts.get("stored only", 0)),
                "reference only": int(counts.get("reference only", 0)),
            }
        )
    return pd.DataFrame(out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--report", default=None, help="folder for the comparison CSVs")
    args = parser.parse_args(argv)

    stored = calc.load_history()
    tables = {n: pd.read_csv(paths.local_path(n)) for n in cfg.UMICH_FILES}
    umich = calc.parse_umich(tables)
    results = {"UMich": compare_cells(stored, umich, cfg.SERIES_COLS)}
    try:
        fred = fetch_fred_series(
            cfg.FRED_SERIES, get_secret("FRED_API_KEY"), cfg.START, "Sentiment"
        )
        results["FRED UMCSENT"] = compare_cells(stored, fred, ["Sentiment"])
    except MissingSecretError:
        print("FRED_API_KEY not set: FRED cross-check skipped.")
    workbook_path = paths.local_path(cfg.SOURCE_WORKBOOK)
    if os.path.exists(workbook_path):
        raw_wb = pd.read_excel(
            workbook_path, sheet_name=cfg.WORKBOOK_SHEET, engine="openpyxl"
        )
        # The workbook as typed, preliminary cells included, to list the corrections.
        workbook = calc.parse_workbook(raw_wb, blank_preliminary=False)
        results["workbook"] = compare_cells(stored, workbook, cfg.SERIES_COLS)
    else:
        print("Workbook not in data/local/: workbook cross-check skipped.")

    summary = pd.concat(
        [summarise(c, ref) for ref, c in results.items()], ignore_index=True
    )
    print(summary.to_string(index=False))
    for ref, cells in results.items():
        diffs = cells[cells["status"] == "mismatch"].copy()
        if ref == "workbook" and not diffs.empty:
            diffs["reason"] = [
                cfg.PRELIMINARY_CELLS.get((c, f"{d:%Y-%m-%d}"), "UNEXPECTED")
                for c, d in zip(diffs["column"], diffs["Date"])
            ]
        print(f"\nMismatches vs {ref}: {len(diffs)}")
        if not diffs.empty:
            print(diffs.to_string(index=False))
        if args.report:
            os.makedirs(args.report, exist_ok=True)
            name = ref.lower().replace(" ", "_")
            cells.to_csv(os.path.join(args.report, f"umcsi_vs_{name}.csv"), index=False)
    if args.report:
        summary.to_csv(
            os.path.join(args.report, "umcsi_validation_summary.csv"), index=False
        )


if __name__ == "__main__":
    main()
