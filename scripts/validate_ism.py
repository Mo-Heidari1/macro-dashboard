"""
Validate a module's committed ISM CSVs (data/ism/) against an ISM workbook's
cached values.

    python scripts/validate_ism.py [--module manufacturing|services]
        [--workbook data/local/<file>.xlsx] --out <folder>

Reads the workbook with pandas.read_excel (independently of the extraction
code) and compares, at 1 dp:
- every month of every sub-index sheet with the module's history CSV
- the Heat Map Summary sheet (months x series) with the same CSV, if the
  workbook has one (a partial update workbook may not: skipped with a note)
- every Sectors cell (Direction and Score) from SECTORS_START on with the
  module's sectors CSV, and lists which months each Sectors block has
Cells listed in the config's BLANKED_CELLS (known workbook errors) are
reported separately as deliberate differences. The workbook is only opened
read-only, so cell comments are never read.
Writes validation_<module>_series.csv, validation_<module>_sectors.csv,
validation_<module>_mismatches.csv and validation_<module>_summary.txt.
"""

import argparse
import datetime
import os
import sys
from types import ModuleType

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths
from src.core.xlsx_values import read_sheets
from src.modules.ism_common.registry import DEFAULT, MODULES

DEFAULT_MODULE = MODULES[DEFAULT]
HEATMAP_SHEET = "Heat Map Summary"


def compare_series(
    xlsx: str, csv: pd.DataFrame, cfg: ModuleType | None = None
) -> tuple[pd.DataFrame, list]:
    """One row per sub-index: ranges, counts, compared cells, mismatches."""
    cfg = cfg or DEFAULT_MODULE
    rows, bad = [], []
    for sheet_name, (value_col, col) in cfg.WORKBOOK_SHEETS.items():
        sheet = pd.read_excel(xlsx, sheet_name=sheet_name, usecols=["Date", value_col])
        sheet = sheet.dropna(subset=["Date", value_col])
        wb = sheet.set_index(pd.to_datetime(sheet["Date"]))[value_col].astype(float)
        stored = csv.set_index("Date")[col].dropna()
        both = wb.index.intersection(stored.index)
        diff = wb.loc[both].round(1) != stored.loc[both].round(1)
        bad += [(d.date(), col, stored[d], wb[d]) for d in both[diff.to_numpy()]]
        rows.append(
            {
                "series": col,
                "workbook range": f"{wb.index.min():%Y-%m}..{wb.index.max():%Y-%m}",
                "workbook months": len(wb),
                "csv months": len(stored),
                "compared": len(both),
                "mismatches": int(diff.sum()),
                "only in workbook": len(wb.index.difference(stored.index)),
                "only in csv": len(stored.index.difference(wb.index)),
            }
        )
    return pd.DataFrame(rows), bad


def compare_heatmap(
    xlsx: str, csv: pd.DataFrame, cfg: ModuleType | None = None
) -> tuple[int, int, str]:
    """
    (cells compared, mismatches, month range) for the Heat Map Summary sheet.
    The header row is the one with a "Month" cell; columns are mapped with
    HEATMAP_LABELS. Error cells (#N/A) count as empty. Rows whose headline is
    0 are skipped: they are autofill placeholders past the workbook's last
    month (a diffusion index cannot be 0).
    """
    cfg = cfg or DEFAULT_MODULE
    raw = pd.read_excel(xlsx, sheet_name=HEATMAP_SHEET, header=None)
    hits = [(r, c) for r in raw.index for c in raw.columns if raw.at[r, c] == "Month"]
    header_row, month_col = hits[0]
    labels = {
        c: cfg.HEATMAP_LABELS[str(raw.at[header_row, c]).strip()]
        for c in raw.columns
        if str(raw.at[header_row, c]).strip() in cfg.HEATMAP_LABELS
    }
    body = raw.loc[header_row + 1 :]
    hm = body[list(labels)].rename(columns=labels).apply(pd.to_numeric, errors="coerce")
    hm.index = pd.to_datetime(body[month_col], errors="coerce")
    headline = hm[cfg.SIGNAL_COL]
    hm = hm[hm.index.notna() & headline.notna() & (headline != 0)]
    series = list(labels.values())
    stored = csv.set_index("Date")[series]
    both = hm.index.intersection(stored.index)
    a, b = hm.loc[both, series], stored.loc[both]
    cells = a.notna() & b.notna()
    bad = (a.round(1) != b.round(1)) & cells
    span = f"{both.min():%Y-%m}..{both.max():%Y-%m}" if len(both) else "none"
    return int(cells.values.sum()), int(bad.values.sum()), span


def read_sectors(xlsx: str, cfg: ModuleType | None = None) -> tuple[pd.DataFrame, dict]:
    """Every Sectors cell as Category/Date/Industry/Direction/Score, plus months per block."""
    cfg = cfg or DEFAULT_MODULE
    ws = read_sheets(xlsx, ["Sectors"])["Sectors"]  # read-only: no comments
    starts = []  # (row, label column, month columns)
    for r in range(1, ws.max_row + 1):
        date_cols = [
            c
            for c in range(2, ws.max_column + 1)
            if isinstance(ws.cell(r, c).value, datetime.datetime)
        ]
        if date_cols and ws.cell(r, date_cols[0] - 1).value:
            starts.append((r, date_cols[0] - 1, date_cols))
    records, months = [], {}
    for i, (start, label_col, cols) in enumerate(starts):
        end = starts[i + 1][0] - 1 if i + 1 < len(starts) else ws.max_row
        label = ws.cell(start, label_col).value
        category = cfg.SECTOR_LABELS.get(label, label)
        months[category] = [pd.Timestamp(ws.cell(start, c).value) for c in cols]
        for r in range(start + 1, end + 1):
            industry = ws.cell(r, label_col).value
            if industry is None:
                continue
            for c in cols:
                direction, score = ws.cell(r, c).value, ws.cell(r, c + 1).value
                if direction is None and score is None:
                    continue
                records.append(
                    (
                        category,
                        pd.Timestamp(ws.cell(start, c).value),
                        industry,
                        direction,
                        score,
                    )
                )
    cols = ["Category", "Date", "Industry", "Direction", "Score"]
    return pd.DataFrame(records, columns=cols), months


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--module", choices=sorted(MODULES), default=DEFAULT)
    parser.add_argument("--workbook", default=None)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    cfg = MODULES[args.module]
    workbook = args.workbook or paths.local_path(cfg.SOURCE_WORKBOOK)
    tag = cfg.PAGE_KEY
    os.makedirs(args.out, exist_ok=True)

    csv = pd.read_csv(
        paths.dataset_path(cfg.DATA_FOLDER, cfg.HISTORY_FILE), parse_dates=["Date"]
    )
    series, bad = compare_series(workbook, csv, cfg)
    if HEATMAP_SHEET in pd.ExcelFile(workbook).sheet_names:
        hm_cells, hm_bad, hm_span = compare_heatmap(workbook, csv, cfg)
        heatmap_line = (
            f"Heat Map Summary ({hm_span}) vs {cfg.HISTORY_FILE}: "
            f"{hm_cells} cells, {hm_bad} mismatches"
        )
    else:
        heatmap_line = (
            f"Heat Map Summary: no such sheet in {os.path.basename(workbook)}, "
            "comparison skipped"
        )

    wb_s, months = read_sectors(workbook, cfg)
    wb_s = wb_s[wb_s["Date"] >= pd.Timestamp(cfg.SECTORS_START)]  # committed range only
    csv_s = pd.read_csv(
        paths.dataset_path(cfg.DATA_FOLDER, cfg.SECTORS_FILE), parse_dates=["Date"]
    )
    key = ["Category", "Date", "Industry"]
    m = wb_s.merge(csv_s, on=key, how="outer", suffixes=("_wb", "_csv"), indicator=True)
    both = m[m["_merge"] == "both"]
    sector_bad = both[
        (both["Direction_wb"] != both["Direction_csv"])
        | (both["Score_wb"] != both["Score_csv"])
    ]
    sector_table = (
        m.assign(month=m["Date"].dt.strftime("%Y-%m"))
        .pivot_table(
            index=["Category", "month"],
            columns="_merge",
            values="Industry",
            aggfunc="count",
            fill_value=0,
            observed=False,
        )
        .rename(columns={"left_only": "workbook only", "right_only": "csv only"})
        .reset_index()
    )
    first = min(min(v) for v in months.values()) if months else None
    last = max(max(v) for v in months.values()) if months else None
    expected = pd.date_range(first, last, freq="MS") if months else []
    missing = {
        c: [d.strftime("%Y-%m") for d in expected if d not in set(ms)]
        for c, ms in months.items()
    }

    series.to_csv(os.path.join(args.out, f"validation_{tag}_series.csv"), index=False)
    sector_table.to_csv(
        os.path.join(args.out, f"validation_{tag}_sectors.csv"), index=False
    )
    pd.DataFrame(bad, columns=["date", "series", "csv", "workbook"]).to_csv(
        os.path.join(args.out, f"validation_{tag}_mismatches.csv"), index=False
    )
    blanked = [
        f"  {col} {month[:7]}: {reason}"
        for (col, month), reason in cfg.BLANKED_CELLS.items()
    ]
    lines = [
        (
            f"{cfg.INDICATOR} CSVs vs {os.path.basename(workbook)} "
            f"(run {pd.Timestamp.now():%Y-%m-%d %H:%M})"
        ),
        "",
        f"Sub-index sheets vs {cfg.HISTORY_FILE}:",
        series.to_string(index=False),
        f"TOTAL compared {series['compared'].sum()}, mismatches {series['mismatches'].sum()}",
        "Deliberately blanked workbook cells (counted as 'only in workbook'):",
        *(blanked or ["  none"]),
        "",
        heatmap_line,
        "",
        (
            f"Sectors: {len(both)} rows in both, {len(sector_bad)} mismatching; "
            f"{(m['_merge'] == 'left_only').sum()} workbook-only rows, "
            f"{(m['_merge'] == 'right_only').sum()} csv-only rows"
        ),
        "Sectors months missing between the first and last month, by block:",
        *[
            f"  {c:<22} {len(months[c])} months; missing: {', '.join(v) or 'none'}"
            for c, v in missing.items()
        ],
    ]
    with open(
        os.path.join(args.out, f"validation_{tag}_summary.txt"), "w", encoding="utf-8"
    ) as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
