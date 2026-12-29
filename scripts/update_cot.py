"""
Build or refresh the COT positioning history from CFTC's own files.

Usage:
    python scripts/update_cot.py            # refresh: append new reports
    python scripts/update_cot.py --rebuild  # rebuild the whole history

Source: CFTC Disaggregated Futures-and-Options Combined reports, the annual
"Historical Compressed" files (https://www.cftc.gov/files/dea/history/),
cached in data/local/cftc/ (git-ignored). No key is needed.

What it does:
1. Refresh: downloads this year's file again (and last year's in January,
   when the new year's file may be short), keeps the contracts in
   config.MARKETS by their fixed CFTC codes, and appends reports newer than
   data/cot/cot_positions.csv. Every value CFTC has revised since it was
   stored is listed and replaced.
   Rebuild: rebuilds the table from every annual file since 2006 (cached
   files are reused; this year's is downloaded again).
2. Lists report dates that share a week (CFTC has reported twice a week,
   Monday and Wednesday data, since December 2026); all are stored.
3. Saves the CSV and runs scripts/validate_cot.py.
"""

import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths
from src.core.loaders import cached_download, parse_cftc_report, read_cftc_zip
from src.modules.cot import calculations as calc
from src.modules.cot import config as cfg


def cache_path(file: str) -> str:
    """Where an annual CFTC file is cached (data/local/cftc/<file>)."""
    return os.path.join(paths.DATA_LOCAL, cfg.CACHE_SUBFOLDER, file)


def load_cftc_files(files: list[str], refresh: list[str] = ()) -> pd.DataFrame:
    """
    The given annual files, parsed (Date, Code, market name and values) for
    every contract; files in `refresh` are downloaded again.
    """
    fields = cfg.CFTC_FIELDS | {cfg.CFTC_NAME_FIELD: "Name"}
    parts = []
    for file in files:
        content = cached_download(
            cfg.CFTC_HISTORY_URL.format(file=file), cache_path(file), file in refresh
        )
        report = parse_cftc_report(
            read_cftc_zip(content), fields, text_cols=("Code", "Name")
        )
        parts.append(report.assign(File=file))
    return pd.concat(parts, ignore_index=True)


def shared_weeks(df: pd.DataFrame) -> list[str]:
    """Report dates (YYYY-MM-DD) that share a Monday-to-Sunday week with another."""
    dates = pd.Series(sorted(df["Date"].unique()))
    weeks = dates.dt.to_period(cfg.WEEK_PERIOD)
    return [f"{d:%Y-%m-%d}" for d in dates[weeks.duplicated(keep=False)]]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """--rebuild rebuilds the whole history instead of appending."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--rebuild", action="store_true", help="rebuild from 2006")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    today = pd.Timestamp.today()
    csv_path = calc.history_path()
    history = calc.load_history() if os.path.exists(csv_path) else None

    if args.rebuild or history is None:
        files = calc.cftc_files(today.year)
    else:
        files = [cfg.CFTC_YEAR_FILE.format(year=today.year)]
        if today.month == 1:
            files.insert(0, cfg.CFTC_YEAR_FILE.format(year=today.year - 1))
    this_year = cfg.CFTC_YEAR_FILE.format(year=today.year)
    print(f"Reading {len(files)} CFTC annual file(s): {files[0]} .. {files[-1]}")
    report = load_cftc_files(files, refresh=[this_year])
    fresh = calc.from_cftc(report)
    print(
        f"CFTC: {len(fresh):,} market-reports for {fresh['Market'].nunique()} markets, "
        f"{fresh['Date'].min():%Y-%m-%d} to {fresh['Date'].max():%Y-%m-%d}"
    )

    if history is None:
        merged, revisions, added = fresh, pd.DataFrame(), len(fresh)
    else:
        merged, revisions = calc.merge_reports(history, fresh)
        if args.rebuild:  # keep only what CFTC now publishes
            dropped = len(merged) - len(fresh)
            print(f"Stored rows no longer in CFTC's files: {dropped}")
            merged = fresh
        added = len(merged) - len(history)
        new_dates = sorted(set(merged["Date"]) - set(history["Date"]))
        span = (
            f" ({new_dates[0]:%Y-%m-%d} to {new_dates[-1]:%Y-%m-%d})"
            if new_dates
            else ""
        )
        print(f"New report dates: {len(new_dates)}{span}")

    shared = [d for d in shared_weeks(merged) if d >= "2026-12-01"]
    earlier = [d for d in shared_weeks(merged) if d < "2026-12-01"]
    if shared:
        print(f"Twice-weekly reports (two in one week) since Dec 2026: {shared}")
    if earlier:
        print(f"WARNING: report dates sharing a week before Dec 2026: {earlier}")
    if len(revisions):
        print(f"CFTC revised {len(revisions)} stored value(s):")
        print(revisions.to_string(index=False))
    else:
        print("No stored value was revised by CFTC.")

    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    merged.to_csv(csv_path, index=False)
    print(
        f"Saved {len(merged):,} rows ({added:+,}) through "
        f"{merged['Date'].max():%Y-%m-%d} to {os.path.relpath(csv_path, paths.ROOT)}"
    )

    import validate_cot  # scripts/validate_cot.py; imports this module

    validate_cot.main([])


if __name__ == "__main__":
    main()
