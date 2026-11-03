"""
Refresh the US recession indicator used for chart shading.

Usage:
    python scripts/update_recessions.py

Downloads the full FRED USREC history (monthly, NBER-based: 1 = recession
month) and rewrites data/recessions/usrec.csv. Needs a free FRED API key in
the FRED_API_KEY environment variable or in .streamlit/secrets.toml; keys
are never accepted on the command line. NBER dates recessions months after
the fact, so earlier months can be revised: the whole file is replaced and
every changed month is printed.
"""

import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import paths, recessions
from src.core.credentials import MissingSecretError, get_secret
from src.core.loaders import fetch_fred_series


def changed_months(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Months added, removed or with a different flag between two USREC frames."""
    col = recessions.VALUE_COL
    both = old.merge(new, on="Date", how="outer", suffixes=("_old", "_new"))
    diff = both[f"{col}_old"].ne(both[f"{col}_new"])
    return both.loc[diff].sort_values("Date").reset_index(drop=True)


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args(argv)
    try:
        api_key = get_secret("FRED_API_KEY")
    except MissingSecretError as exc:
        print(exc)
        sys.exit(1)

    fresh = fetch_fred_series(
        recessions.SERIES_ID, api_key, "1850-01-01", recessions.VALUE_COL
    ).dropna()
    fresh[recessions.VALUE_COL] = fresh[recessions.VALUE_COL].astype(int)

    out = paths.dataset_path(recessions.DATA_FOLDER, recessions.HISTORY_FILE)
    if os.path.exists(out):
        changes = changed_months(recessions.load_recessions(out), fresh)
        print(f"{len(changes)} month(s) added or changed")
        if not changes.empty:
            print(changes.to_string(index=False))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fresh.to_csv(out, index=False, date_format="%Y-%m-%d")
    print(
        f"Wrote {len(fresh)} months ({fresh['Date'].min():%Y-%m} to "
        f"{fresh['Date'].max():%Y-%m}) to {os.path.relpath(out, paths.ROOT)}"
    )


if __name__ == "__main__":
    main()
