"""
Type in one month of UMich Consumer Sentiment (final reading) into the
local-only history data/local/umcsi_history.csv.

Usage:
    python scripts/update_umcsi.py --month 2026-11 --sentiment 50.0
        --expectations 48.0 --current 53.0 --final

UMich publishes a preliminary reading mid-month and the final at month-end;
only finals are stored, so --final is required to confirm the figures are
the final release. An existing month is replaced. For several months at
once, use scripts/extract_umcsi.py --from-umich --months instead.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths
from src.modules.umcsi import calculations as calc

VALUE_RANGE = (0.0, 200.0)  # sanity bounds for an index level


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Month, the three index levels and the --final confirmation."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--month", required=True, help="YYYY-MM")
    parser.add_argument("--sentiment", type=float, required=True)
    parser.add_argument("--expectations", type=float, required=True)
    parser.add_argument(
        "--current", type=float, required=True, help="Current Conditions"
    )
    parser.add_argument(
        "--final", action="store_true", help="confirm this is the final reading"
    )
    parser.add_argument("--out", default=None, help=argparse.SUPPRESS)  # tests only
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if not args.final:
        sys.exit(
            "Not saved: pass --final to confirm these are UMich's final figures "
            "(preliminary mid-month readings are never stored)."
        )
    values = {
        "Sentiment": args.sentiment,
        "Expectations": args.expectations,
        "Current Conditions": args.current,
    }
    lo, hi = VALUE_RANGE
    bad = [k for k, v in values.items() if not lo < v < hi]
    if bad:
        sys.exit(f"Not saved: {', '.join(bad)} outside {lo:g}-{hi:g}.")

    path = args.out or calc.local_history_path()
    history = calc.load_history(path)
    history = calc.add_month(history, args.month + "-01", values)
    history.to_csv(path, index=False, date_format="%Y-%m-%d")
    print(
        f"Saved {args.month} to {os.path.relpath(path, paths.ROOT)} ({len(history)} months)"
    )


if __name__ == "__main__":
    main()
