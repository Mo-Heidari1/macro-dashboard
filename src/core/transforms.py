"""
Shared time-series maths used by more than one module. Pure functions: no
I/O, no global state, no Streamlit.
"""

import pandas as pd


def change_over(
    df: pd.DataFrame,
    col: str,
    lookback: pd.Timedelta | pd.DateOffset,
    date_col: str = "Date",
) -> float | None:
    """
    Last populated value of `col` (walking back past incomplete rows) minus
    the last value dated on or before (its date - lookback), rounded to 4 dp.
    Calendar-based, so it means the same thing on weekly, daily or
    mixed-cadence data. The comparison value must be less than one further
    lookback older than that (so a missing month can't turn MoM into a
    12-month change). None if `col` has no values or no comparison value
    qualifies.
    """
    last = last_valid(df, col, date_col)
    if last is None:
        return None
    as_of, cur = last
    target = as_of - lookback
    window = (df[date_col] <= target) & (df[date_col] > target - lookback)
    earlier = df.loc[window, col].dropna()
    if earlier.empty:
        return None
    return round(cur - earlier.iloc[-1], 4)


def last_valid(
    df: pd.DataFrame, col: str, date_col: str = "Date"
) -> tuple[pd.Timestamp, float] | None:
    """(date, value) of the most recent populated value of `col`, or None."""
    valid = df.loc[df[col].notna(), [date_col, col]]
    if valid.empty:
        return None
    return valid[date_col].iloc[-1], float(valid[col].iloc[-1])


def last_complete_row(df: pd.DataFrame, cols: list[str]) -> int | None:
    """
    Positional index of the most recent row where every column in `cols`
    is populated, walking backward from the end. None if no row qualifies.
    """
    complete = df[cols].notna().all(axis=1).to_numpy()
    for i in range(len(df) - 1, -1, -1):
        if complete[i]:
            return i
    return None


def row_on_or_before(
    df: pd.DataFrame, date: pd.Timestamp, date_col: str = "Date"
) -> pd.Series | None:
    """
    Last row of an ascending `df` dated on or before `date`, for
    calendar-based comparisons that don't depend on row cadence.
    None if every row is later than `date`.
    """
    earlier = df[df[date_col] <= date]
    if earlier.empty:
        return None
    return earlier.iloc[-1]


def zscore_last(series: pd.Series, min_periods: int = 2) -> float | None:
    """
    Z-score of the last value against the whole `series` (sample std).
    None if fewer than `min_periods` non-missing values or zero variance.
    """
    values = series.dropna()
    if len(values) < max(min_periods, 2):
        return None
    std = values.std(ddof=1)
    if std == 0 or pd.isna(std):
        return None
    return float((values.iloc[-1] - values.mean()) / std)


def rolling_mean_change(series: pd.Series, window: int) -> pd.Series:
    """
    At each point, the mean of the last `window` values minus the mean of
    the `window` values before them (e.g. 3m average vs prior 3m average).
    NaN until 2 * window values are available. Pass a gap-free series.
    """
    avg = series.rolling(window).mean()
    return avg - avg.shift(window)


def momentum_trend(momentum: pd.Series, band: float) -> pd.DataFrame:
    """
    Trend with hysteresis from a momentum series, as columns "stable" and
    "trend" ("rising" | "falling") on the same index:
    - momentum outside ±band: trend = its sign
    - inside the band (stable): the prior month's trend carries forward
    - before any month has momentum, or a stable month with no prior trend:
      the sign of the momentum, 0 or missing counting as rising
    Months with missing momentum are stable and don't set the prior trend.
    """
    stables, trends, prior = [], [], None
    for m in momentum:
        stable = bool(pd.isna(m) or abs(m) <= band)
        if not stable:
            trend = "rising" if m > 0 else "falling"
        elif prior is not None:
            trend = prior
        else:
            trend = "rising" if pd.isna(m) or m >= 0 else "falling"
        stables.append(stable)
        trends.append(trend)
        if not pd.isna(m):  # months before momentum exists don't set a trend
            prior = trend
    return pd.DataFrame({"stable": stables, "trend": trends}, index=momentum.index)
