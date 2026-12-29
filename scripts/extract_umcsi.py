"""
Extraction: UMich Consumer Sentiment sources (data/local/) -> the committed
history CSV data/umcsi/umcsi_history.csv (published with permission from the
University of Michigan).

Sources, both kept in data/local/ (git-ignored):
- the workbook (config SOURCE_WORKBOOK, sheet WORKBOOK_SHEET)
- UMich's own monthly tables tbmics.csv and tbmiccice.csv (finals for all
  three series), downloaded from https://www.sca.isr.umich.edu/tables.html

Full rebuild:
    python scripts/extract_umcsi.py [--from-umich]
Import specific months, keeping everything else:
    python scripts/extract_umcsi.py --from-umich --months 2026-07,2026-08
        [--report <folder>]

Only final readings are stored. Requested months must have all three series
in the source, and the workbook cells listed in config PRELIMINARY_CELLS
(preliminary readings typed in place of the final) are left empty, so the
UMich final fills them. In --months mode the requested months are added (or
replaced), revisions the source made to stored months are applied, and
nothing is deleted; every revision and every difference not applied is
printed and, with --report, saved as CSV.
"""

import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths
from src.core.monthly_import import merge_months
from src.modules.umcsi import calculations as calc
from src.modules.umcsi import config as cfg


def read_workbook(path: str) -> pd.DataFrame:
    """The workbook's data sheet as one row per month (see calc.parse_workbook)."""
    raw = pd.read_excel(path, sheet_name=cfg.WORKBOOK_SHEET, engine="openpyxl")
    return calc.parse_workbook(raw)


def read_umich(folder: str) -> pd.DataFrame:
    """UMich's monthly tables in `folder` as one row per month (see calc.parse_umich)."""
    tables = {name: pd.read_csv(os.path.join(folder, name)) for name in cfg.UMICH_FILES}
    return calc.parse_umich(tables)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--from-umich",
        action="store_true",
        help="read UMich's tbmics.csv / tbmiccice.csv instead of the workbook",
    )
    parser.add_argument("--workbook", default=None)
    parser.add_argument(
        "--umich-dir", default=None, help="folder with the UMich tables (data/local/)"
    )
    parser.add_argument("--months", default=None, help="e.g. 2026-07,2026-08")
    parser.add_argument(
        "--report", default=None, help="folder for the merge report CSV"
    )
    parser.add_argument("--out", default=None, help=argparse.SUPPRESS)  # tests only
    args = parser.parse_args(argv)

    if args.from_umich:
        incoming = read_umich(args.umich_dir or paths.DATA_LOCAL)
        source = "UMich tables"
    else:
        incoming = read_workbook(args.workbook or paths.local_path(cfg.SOURCE_WORKBOOK))
        source = "workbook"
    out_path = args.out or calc.history_path()

    if args.months:
        months = [pd.Timestamp(m + "-01") for m in args.months.split(",")]
        missing = calc.incomplete_months(incoming, months)
        if missing:
            sys.exit(
                f"Not imported: {', '.join(missing)} missing a series in the {source}. "
                "Only complete final readings are stored."
            )
        current = calc.load_history(out_path)
        history, report = merge_months(
            current, incoming, ["Date"], cfg.SERIES_COLS, months
        )
        counts = report["kind"].value_counts().items()
        print(f"{source}: " + ", ".join(f"{k}={n}" for k, n in counts))
        revised = report[report["kind"] == "revised"]
        print(
            revised.to_string(index=False)
            if not revised.empty
            else "  no revised values"
        )
        if args.report:
            os.makedirs(args.report, exist_ok=True)
            report.to_csv(os.path.join(args.report, "umcsi_import.csv"), index=False)
    else:
        history = incoming

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    history.to_csv(out_path, index=False, date_format="%Y-%m-%d")
    print(
        f"Wrote {os.path.relpath(out_path, paths.ROOT)}: {len(history)} months, "
        f"{history['Date'].min():%Y-%m} to {history['Date'].max():%Y-%m} (from the {source})"
    )


if __name__ == "__main__":
    main()
