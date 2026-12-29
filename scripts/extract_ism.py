"""
Extraction: ISM source workbook (data/local/) -> committed CSVs in data/ism/.

Full rebuild from a module's configured workbook (SOURCE_WORKBOOK):
    python scripts/extract_ism.py [--module manufacturing|services]
Import specific months from a newer workbook, keeping everything else:
    python scripts/extract_ism.py --module services --workbook data/local/<file>.xlsx
        --months 2026-07,2026-08,2026-09 --report <folder>

In --months mode the requested months are added (or replaced), revisions the
workbook made to months already stored are applied, and nothing is deleted;
every revision and every difference not applied is printed and, with
--report, saved as CSV.

Produces the module's committed data files in data/ism/ (sector rankings only
from SECTORS_START on; the workbook itself stays in data/local/, git-ignored):
- history CSV     wide format, one row per month, one column per sub-index.
- sectors CSV     long format: Category, Date, Industry, Direction, Score
                  (melted from the wide 'Sectors' sheet).

Every sub-index sheet auto-fills future dates with blank values (autofill
artifact in the source file) — we filter to rows where the value column is
non-null rather than trusting max_row. Cells listed in the config's
BLANKED_CELLS (known errors in the workbook) are left empty.

The workbook is opened read-only (cell values only): cell comments, which can
hold ISM industry commentary, are never read.

A partial workbook with only the new months (same sheets, plus a Sectors
sheet) works with --months: stored rows it doesn't contain are kept.
"""

import argparse
import datetime
import os
import sys
from types import ModuleType

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths
from src.core.monthly_import import merge_months
from src.core.xlsx_values import read_sheets
from src.modules.ism_common.registry import DEFAULT, MODULES

DEFAULT_MODULE = MODULES[DEFAULT]
XLSX_PATH = paths.local_path(DEFAULT_MODULE.SOURCE_WORKBOOK)


def extract_sheet(ws, value_col_name: str) -> pd.DataFrame:
    """Read a Date/value-column sheet, keeping only rows with a real value."""
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    date_idx = headers.index("Date") + 1
    val_idx = headers.index(value_col_name) + 1

    rows = []
    for r in range(2, ws.max_row + 1):
        date = ws.cell(r, date_idx).value
        val = ws.cell(r, val_idx).value
        if date is None or val is None:
            continue
        rows.append((pd.Timestamp(date), float(val)))
    return pd.DataFrame(rows, columns=["Date", value_col_name])


def sector_header(ws, r: int) -> tuple[int, list[int]] | None:
    """
    (label column, month columns) if row `r` is a Sectors block header: a
    category label immediately left of the first month date. None otherwise.
    """
    date_cols = [
        c
        for c in range(2, ws.max_column + 1)
        if isinstance(ws.cell(r, c).value, datetime.datetime)
    ]
    if not date_cols or ws.cell(r, date_cols[0] - 1).value is None:
        return None
    return date_cols[0] - 1, date_cols


def extract_sectors(ws, cfg: ModuleType | None = None) -> pd.DataFrame:
    """
    Melt the Sectors sheet into a long DataFrame: Category, Date, Industry,
    Direction, Score.

    The sheet is NOT one flat industry table — it's a stack of sub-tables,
    one per category (the headline plus each sub-index that ISM publishes an
    industry breakdown for). Each sub-table starts with a header row where a
    category label sits immediately left of the month dates (column B in the
    Manufacturing workbook, column A in the Services one), and the dates sit
    above (Direction, Score) column pairs; then its industry rows, labelled
    in the same column, ending at the next header row.

    Month headers are read from every column, not every other column: the
    pairs can shift by one where a spacer column was left (e.g. after a
    gap in the months), and a fixed every-other-column step would skip them.
    """
    cfg = cfg or DEFAULT_MODULE
    headers = []  # (row, label_col, category, [(date, direction_col, score_col), ...])
    for r in range(1, ws.max_row + 1):
        found = sector_header(ws, r)
        if found is None:
            continue
        label_col, date_cols = found
        months = [(pd.Timestamp(ws.cell(r, c).value), c, c + 1) for c in date_cols]
        headers.append((r, label_col, ws.cell(r, label_col).value, months))

    records = []
    for i, (start_row, label_col, category, months) in enumerate(headers):
        end_row = headers[i + 1][0] - 1 if i + 1 < len(headers) else ws.max_row
        for r in range(start_row + 1, end_row + 1):
            industry = ws.cell(r, label_col).value
            if industry is None:
                continue
            for date, dcol, scol in months:
                direction = ws.cell(r, dcol).value
                score = ws.cell(r, scol).value
                if direction is None and score is None:
                    continue
                records.append((category, date, industry, direction, score))
    out = pd.DataFrame(
        records, columns=["Category", "Date", "Industry", "Direction", "Score"]
    )
    out["Category"] = out["Category"].replace(cfg.SECTOR_LABELS)
    return out


def extract_workbook(
    path: str, cfg: ModuleType | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    (history, sectors) extracted from an ISM workbook's cached values. The
    workbook is opened read-only, so cell comments are never loaded.
    """
    cfg = cfg or DEFAULT_MODULE
    wb = read_sheets(path, [*cfg.WORKBOOK_SHEETS, "Sectors"])
    merged = None
    for sheet_name, (value_col, out_col) in cfg.WORKBOOK_SHEETS.items():
        df = extract_sheet(wb[sheet_name], value_col)
        df = df.rename(columns={value_col: out_col})
        merged = df if merged is None else merged.merge(df, on="Date", how="outer")
    history = merged.sort_values("Date").reset_index(drop=True)
    history = history[["Date"] + cfg.SUBINDEX_COLS]
    for col, month in cfg.BLANKED_CELLS:
        history.loc[history["Date"] == pd.Timestamp(month), col] = float("nan")
    return history, extract_sectors(wb["Sectors"], cfg)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--module", choices=sorted(MODULES), default=DEFAULT)
    parser.add_argument("--workbook", default=None)
    parser.add_argument("--months", default=None, help="e.g. 2026-07,2026-08")
    parser.add_argument(
        "--report", default=None, help="folder for the merge report CSVs"
    )
    args = parser.parse_args()
    cfg = MODULES[args.module]
    workbook = args.workbook or paths.local_path(cfg.SOURCE_WORKBOOK)

    history, sectors = extract_workbook(workbook, cfg)
    # Only rankings from SECTORS_START on are ever written (and committed).
    sectors = sectors[sectors["Date"] >= pd.Timestamp(cfg.SECTORS_START)]
    history_path = paths.dataset_path(cfg.DATA_FOLDER, cfg.HISTORY_FILE)
    sectors_path = paths.dataset_path(cfg.DATA_FOLDER, cfg.SECTORS_FILE)

    if args.months:
        months = [pd.Timestamp(m + "-01") for m in args.months.split(",")]
        current_h = pd.read_csv(history_path, parse_dates=["Date"])
        current_s = pd.read_csv(sectors_path, parse_dates=["Date"])
        history, report_h = merge_months(
            current_h, history, ["Date"], cfg.SUBINDEX_COLS, months
        )
        sectors, report_s = merge_months(
            current_s,
            sectors,
            ["Category", "Industry", "Date"],
            ["Direction", "Score"],
            months,
        )
        for name, rep in (("history", report_h), ("sectors", report_s)):
            counts = rep["kind"].value_counts().items()
            print(f"\n{name}: " + ", ".join(f"{k}={n}" for k, n in counts))
            print(
                rep[rep["kind"] == "revised"].to_string(index=False)
                if (rep["kind"] == "revised").any()
                else "  no revised values"
            )
            if args.report:
                os.makedirs(args.report, exist_ok=True)
                rep.to_csv(
                    os.path.join(args.report, f"{cfg.PAGE_KEY}_import_{name}.csv"),
                    index=False,
                )

    os.makedirs(paths.dataset_dir(cfg.DATA_FOLDER), exist_ok=True)
    history.to_csv(history_path, index=False)
    print(
        f"Wrote {history_path}: {len(history)} rows, "
        f"{history['Date'].min().date()} to {history['Date'].max().date()}"
    )
    sectors.to_csv(sectors_path, index=False)
    print(
        f"Wrote {sectors_path}: {len(sectors)} rows, "
        f"{sectors['Date'].nunique()} months, {sectors['Industry'].nunique()} industries"
    )


if __name__ == "__main__":
    main()
