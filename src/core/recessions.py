"""
US recession dates for chart shading (CLAUDE.md style rule: long US
time-series charts show recessions).

Series: FRED USREC, the NBER-based recession indicator (1 = the month is in
a recession, 0 = not). Public data, committed in data/recessions/ and
refreshed with scripts/update_recessions.py. Pure functions only: the page
loads the CSV and passes the periods to the chart builders.
"""

import pandas as pd

from src.core import paths

SERIES_ID = "USREC"
DATA_FOLDER = "recessions"
HISTORY_FILE = "usrec.csv"
VALUE_COL = "USREC"
SOURCE = (
    "Shaded areas: US recessions, NBER-based recession indicator (FRED series "
    "USREC, Federal Reserve Bank of St. Louis)."
)


def load_recessions(path: str | None = None) -> pd.DataFrame:
    """Load the committed monthly USREC series (Date, USREC), sorted by date."""
    path = path or paths.dataset_path(DATA_FOLDER, HISTORY_FILE)
    df = pd.read_csv(path, parse_dates=["Date"])
    return df.sort_values("Date").reset_index(drop=True)


def recession_periods(
    df: pd.DataFrame, value_col: str = VALUE_COL
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """
    (start, end) of each run of recession months. Start is the first day of
    the first recession month; end is the first day of the month after the
    last one, so the shading covers whole months. A run still open at the
    last row ends one month after that row. Missing values count as 0.
    """
    flags = df[value_col].fillna(0).astype(int).to_numpy()
    dates = pd.to_datetime(df["Date"]).dt.to_period("M").dt.to_timestamp().to_list()
    periods, start = [], None
    for date, flag in zip(dates, flags):
        if flag and start is None:
            start = date
        elif not flag and start is not None:
            periods.append((start, date))
            start = None
    if start is not None:
        periods.append((start, dates[-1] + pd.DateOffset(months=1)))
    return periods
