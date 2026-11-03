"""
Run this once a month to add the latest ISM Report On Business numbers to
the dashboard (Manufacturing by default, or --module services).

There is no free, terms-compliant API for ISM's data (it's a proprietary,
licensed report) — you still have to type in the published numbers by
hand, same as the source Excel workbook required. This script just makes
that a 30-second CLI prompt instead of a multi-sheet Excel edit.

Get the numbers from ismworld.org's monthly Report on Business (the headline
index + its sub-indices). Flags are the module's column names in lower case
with dashes, e.g. --new-orders, --business-activity.

Usage:
    python scripts/update_ism.py                    interactive prompts
    python scripts/update_ism.py --date 2026-07-01 --pmi 53.5 --new-orders 57.0 \\
        --production 53.0 --employment 50.0 --deliveries 56.0 \\
        --inventories 51.0 --customer-inventories 43.0 --prices 70.0 \\
        --order-backlog 51.0 --exports 49.0 --imports 53.0
    python scripts/update_ism.py --module services --date 2026-07-01 \\
        --services-pmi 54.0 --business-activity 55.0 ...
"""

import argparse
import os
import sys
from types import ModuleType

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths
from src.modules.ism_common.registry import DEFAULT, MODULES

DEFAULT_MODULE = MODULES[DEFAULT]
# The default module's committed history file.
CSV_PATH = paths.dataset_path(DEFAULT_MODULE.DATA_FOLDER, DEFAULT_MODULE.HISTORY_FILE)


def flag_names(cfg: ModuleType) -> dict:
    """CLI flag name (argparse dest) -> history CSV column, e.g. new_orders -> New Orders."""
    return {col.lower().replace(" ", "_"): col for col in cfg.SUBINDEX_COLS}


def prompt_for_values(cfg: ModuleType) -> dict:
    print(f"Enter this month's {cfg.REPORT_NAME} values.")
    print(
        "(Leave blank and press Enter to skip a sub-index that hasn't been published yet.)\n"
    )
    date_str = input("Report month (YYYY-MM-01): ").strip()
    values = {"Date": date_str}
    for col in cfg.SUBINDEX_COLS:
        raw = input(f"{col}: ").strip()
        values[col] = float(raw) if raw else None
    return values


def values_from_args(args, cfg: ModuleType) -> dict:
    values = {"Date": args.date}
    for arg_name, col in flag_names(cfg).items():
        values[col] = getattr(args, arg_name)
    return values


def update(values: dict, cfg: ModuleType | None = None, csv_path: str | None = None):
    """Add or replace one month in the module's committed history file."""
    cfg = cfg or DEFAULT_MODULE
    if csv_path is None:
        csv_path = (
            CSV_PATH
            if cfg is DEFAULT_MODULE
            else paths.dataset_path(cfg.DATA_FOLDER, cfg.HISTORY_FILE)
        )
    date = pd.Timestamp(values["Date"])
    history = pd.read_csv(csv_path, parse_dates=["Date"])

    new_row = {"Date": date}
    for col in cfg.SUBINDEX_COLS:
        new_row[col] = values.get(col)

    history = history[
        history["Date"] != date
    ]  # dedupe: drop existing row for this month, if any
    # Sub-indices left blank stay NaN; dropping them from the one-row frame
    # avoids pandas' deprecated all-NA dtype inference in concat.
    new_frame = pd.DataFrame([new_row]).dropna(axis=1, how="all")
    history = pd.concat([history, new_frame], ignore_index=True)
    history = history.sort_values("Date").reset_index(drop=True)
    history.to_csv(csv_path, index=False)

    # Report MoM change vs the prior month, for confirmation.
    history_sorted = history.sort_values("Date").reset_index(drop=True)
    idx = history_sorted.index[history_sorted["Date"] == date][0]
    print(f"\nSaved {date.strftime('%Y-%m-%d')} to {csv_path}")
    if idx > 0:
        prior = history_sorted.iloc[idx - 1]
        print(f"{'Sub-Index':<22}{'New':>8}{'Prior':>8}{'Change':>9}")
        for col in cfg.SUBINDEX_COLS:
            cur, prev = new_row.get(col), prior[col]
            if cur is None or pd.isna(cur):
                continue
            change = f"{cur - prev:+.1f}" if pd.notna(prev) else "n/a"
            prev_disp = f"{prev:.1f}" if pd.notna(prev) else "n/a"
            print(f"{col:<22}{cur:>8.1f}{prev_disp:>8}{change:>9}")


def parse_args(argv: list[str] | None = None) -> tuple[argparse.Namespace, ModuleType]:
    """Parse --module first, then the chosen module's sub-index flags."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--module", choices=sorted(MODULES), default=DEFAULT)
    known, _ = pre.parse_known_args(argv)
    cfg = MODULES[known.module]

    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[pre],
    )
    parser.add_argument("--date", help="Report month, e.g. 2026-07-01")
    for arg_name in flag_names(cfg):
        parser.add_argument(f"--{arg_name.replace('_', '-')}", type=float, default=None)
    return parser.parse_args(argv), cfg


def main():
    args, cfg = parse_args()

    if args.date:
        values = values_from_args(args, cfg)
    else:
        values = prompt_for_values(cfg)

    if not values.get("Date"):
        print("A report month (--date or interactive prompt) is required.")
        sys.exit(1)

    update(values, cfg)


if __name__ == "__main__":
    main()
