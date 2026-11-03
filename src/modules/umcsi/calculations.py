"""
UMich Consumer Sentiment (UMCSI) — calculation layer.

Pure functions: DataFrames in, DataFrames out. Series, thresholds and labels
come from config.py.
- parse_workbook() / parse_umich(): source extracts -> one row per month
  (Date first-of-month, Sentiment, Expectations, Current Conditions)
- add_gap(), gap_history(): Expectations minus Current Conditions
- summary_table(): latest value, 10-year average, MoM and YoY per series
- regime_history() / get_signal(): level vs its trailing 10-year average x
  momentum, with the same hysteresis as the ISM modules

Data cadence: MONTHLY, from Jan 1978. Licence R: the data lives only in
data/local/ (see config.py).
"""

import os

import pandas as pd

from src.core import paths
from src.core.signals import direction_label
from src.core.transforms import (
    change_over,
    last_complete_row,
    last_valid,
    momentum_trend,
    rolling_mean_change,
    zscore_last,
)
from src.modules.umcsi import config as cfg

# ---------- loading and parsing ----------


def local_history_path() -> str:
    """Path of the local-only history CSV (data/local/umcsi_history.csv)."""
    return paths.local_path(cfg.HISTORY_FILE)


def has_local_data(path: str | None = None) -> bool:
    """True when the local history CSV exists (never true on the public app)."""
    return os.path.exists(path or local_history_path())


def load_history(path: str | None = None) -> pd.DataFrame:
    """Load the local monthly history, sorted by date. Raises if it is missing."""
    df = pd.read_csv(path or local_history_path(), parse_dates=["Date"])
    return df.sort_values("Date").reset_index(drop=True)


def _tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Months from START on, all-empty months dropped, Date + SERIES_COLS."""
    df = df[df["Date"] >= pd.Timestamp(cfg.START)]
    df = df.dropna(subset=cfg.SERIES_COLS, how="all")
    return df[["Date", *cfg.SERIES_COLS]].sort_values("Date").reset_index(drop=True)


def parse_workbook(raw: pd.DataFrame, blank_preliminary: bool = True) -> pd.DataFrame:
    """
    The workbook sheet (Date as month-end, one column per series) as one row
    per month dated the 1st; months with no values are dropped. Cells in
    PRELIMINARY_CELLS are then left empty (their month is kept) so the UMich
    final fills them; blank_preliminary=False keeps the workbook as typed.
    """
    df = raw.rename(columns=cfg.WORKBOOK_COLUMNS)
    df = df[pd.to_datetime(df["Date"], errors="coerce").notna()].copy()
    df["Date"] = pd.to_datetime(df["Date"]).dt.to_period("M").dt.to_timestamp()
    for col in cfg.SERIES_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = _tidy(df)
    if blank_preliminary:
        for col, month in cfg.PRELIMINARY_CELLS:
            df.loc[df["Date"] == pd.Timestamp(month), col] = float("nan")
    return df


def parse_umich(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    UMich's monthly tables (Month name, YYYY, value columns; keyed by file
    name as in UMICH_FILES) merged into one row per month dated the 1st.
    """
    merged = None
    for name, columns in cfg.UMICH_FILES.items():
        raw = tables[name]
        df = pd.DataFrame(
            {
                "Date": pd.to_datetime(
                    raw["Month"].str.strip() + " " + raw["YYYY"].astype(str),
                    format="%B %Y",
                )
            }
        )
        for src, out in columns.items():
            df[out] = pd.to_numeric(raw[src], errors="coerce")
        merged = df if merged is None else merged.merge(df, on="Date", how="outer")
    return _tidy(merged)


def incomplete_months(df: pd.DataFrame, months: list[pd.Timestamp]) -> list[str]:
    """Requested months missing from `df` or missing any series (YYYY-MM)."""
    have = df.set_index("Date")[cfg.SERIES_COLS]
    out = []
    for m in months:
        m = pd.Timestamp(m)
        if m not in have.index or have.loc[m].isna().any():
            out.append(f"{m:%Y-%m}")
    return out


def add_month(df: pd.DataFrame, date, values: dict) -> pd.DataFrame:
    """Add or replace one month (dated the 1st) and return the sorted history."""
    date = pd.Timestamp(date).to_period("M").to_timestamp()
    row = pd.DataFrame([{"Date": date, **{c: values.get(c) for c in cfg.SERIES_COLS}}])
    row = row.dropna(axis=1, how="all")  # an empty column would change dtypes
    out = pd.concat([df[df["Date"] != date], row], ignore_index=True)
    out = out.reindex(columns=df.columns)
    return out.sort_values("Date").reset_index(drop=True)


# ---------- derived series ----------


def add_gap(df: pd.DataFrame) -> pd.DataFrame:
    """Copy of `df` with GAP_COL = Expectations minus Current Conditions."""
    out = df.copy()
    out[cfg.GAP_COL] = (out["Expectations"] - out["Current Conditions"]).round(4)
    return out


def trailing_norm(series: pd.Series) -> pd.Series:
    """
    Trailing NORM_WINDOW_MONTHS average at each point (current value
    included); the average of all values so far while history is shorter.
    """
    return series.rolling(cfg.NORM_WINDOW_MONTHS, min_periods=1).mean()


def level_side(level: float, norm: float) -> str:
    """ "above" when the level is at or above its norm, otherwise "below"."""
    return "above" if round(level - norm, 6) >= 0 else "below"


def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """
    Per series (and the gap): last value, its 10-year average, the
    difference, status vs the average, and MoM / YoY changes, each from the
    series' own last populated month (dated in "As of").
    """
    df = add_gap(df)
    out = []
    for col in [*cfg.SERIES_COLS, cfg.GAP_COL]:
        last = last_valid(df, col)
        row = {"Series": col, "As of": None, "Current": None, cfg.NORM_LABEL: None}
        row.update(
            {f"vs {cfg.NORM_LABEL}": None, "Status": cfg.STATUS_LABELS["missing"]}
        )
        if last:
            values = df.loc[df["Date"] <= last[0], col].dropna()
            norm = round(float(trailing_norm(values).iloc[-1]), 4)
            row.update(
                {
                    "As of": last[0].strftime("%Y-%m-%d"),
                    "Current": last[1],
                    cfg.NORM_LABEL: norm,
                    f"vs {cfg.NORM_LABEL}": round(last[1] - norm, 4),
                    "Status": cfg.STATUS_LABELS[level_side(last[1], norm)],
                }
            )
        for label, months in cfg.SUMMARY_LOOKBACK_MONTHS.items():
            row[label] = change_over(df, col, pd.DateOffset(months=months))
        out.append(row)
    return pd.DataFrame(out)


def gap_history(df: pd.DataFrame) -> pd.DataFrame:
    """Months with both sub-indices: Date, both sub-indices, Gap and its 10y average."""
    out = add_gap(df)[["Date", "Expectations", "Current Conditions", cfg.GAP_COL]]
    out = out.dropna().reset_index(drop=True)
    out[f"{cfg.GAP_COL} {cfg.NORM_LABEL}"] = trailing_norm(out[cfg.GAP_COL]).round(4)
    return out


def sentiment_regime(level: float, norm: float, trend: str) -> str:
    """Quadrant regime from the level vs its 10-year average and the trend."""
    return cfg.REGIMES[(level_side(level, norm), trend)]


def regime_history(df: pd.DataFrame) -> pd.DataFrame:
    """
    Month-by-month regime: Date, level, norm (trailing 10-year average),
    momentum (3m average vs prior 3m), stable (momentum inside
    ±DIRECTION_BAND), trend and regime. A stable month keeps the prior
    month's trend (transforms.momentum_trend).
    """
    out = df[["Date", cfg.SIGNAL_COL]].dropna().reset_index(drop=True)
    out = out.rename(columns={cfg.SIGNAL_COL: "level"})
    out["norm"] = trailing_norm(out["level"]).round(4)
    out["momentum"] = rolling_mean_change(out["level"], cfg.DIRECTION_WINDOW).round(4)
    out[["stable", "trend"]] = momentum_trend(out["momentum"], cfg.DIRECTION_BAND)
    out["regime"] = [
        sentiment_regime(lv, n, t)
        for lv, n, t in zip(out["level"], out["norm"], out["trend"])
    ]
    return out


def gap_note(gap: float, gap_norm: float, gap_zscore: float | None) -> str | None:
    """
    Sentence on the Expectations - Current Conditions gap for the market
    read: when its z-score is at or beyond ±GAP_ZSCORE_NOTE, or when the gap
    is above zero. None otherwise.
    """
    if gap_zscore is not None and gap_zscore >= cfg.GAP_ZSCORE_NOTE:
        key = "high"
    elif gap_zscore is not None and gap_zscore <= -cfg.GAP_ZSCORE_NOTE:
        key = "low"
    elif gap > 0:
        key = "positive"
    else:
        return None
    return cfg.GAP_NOTES[key].format(gap=gap, norm=gap_norm)


def get_signal(df: pd.DataFrame) -> dict:
    """
    Headline reading in the shared signal schema, as of the last month with
    all three series populated (walking back past incomplete months).
    Change is MoM; direction and regime use the 3-month average vs the
    prior 3-month average with hysteresis (see regime_history); z-score is
    vs the trailing 10 years; extreme when |z| >= EXTREME_ZSCORE. Adds the
    optional gap keys, and a gap note to market_read (see gap_note).
    """
    i = last_complete_row(df, cfg.SERIES_COLS)
    if i is None:
        raise ValueError(f"No row has all of {cfg.SERIES_COLS} populated")
    history = df.iloc[: i + 1]
    series = history[cfg.SIGNAL_COL].dropna()
    level = float(series.iloc[-1])
    change = round(level - float(series.iloc[-2]), 4) if len(series) > 1 else None

    latest = regime_history(history).iloc[-1]
    momentum = None if pd.isna(latest["momentum"]) else float(latest["momentum"])
    z = zscore_last(series.tail(cfg.ZSCORE_WINDOW_MONTHS), cfg.ZSCORE_MIN_PERIODS)
    z = None if z is None else round(z, 2)

    gaps = gap_history(history)
    gap = float(gaps[cfg.GAP_COL].iloc[-1])
    gap_norm = float(gaps[f"{cfg.GAP_COL} {cfg.NORM_LABEL}"].iloc[-1])
    gap_z = zscore_last(
        gaps[cfg.GAP_COL].tail(cfg.ZSCORE_WINDOW_MONTHS), cfg.ZSCORE_MIN_PERIODS
    )
    gap_z = None if gap_z is None else round(gap_z, 2)

    regime = latest["regime"]
    reads = cfg.MARKET_READ_STABLE if latest["stable"] else cfg.MARKET_READ
    note = gap_note(gap, gap_norm, gap_z)
    market_read = reads[regime] if note is None else f"{reads[regime]} {note}"
    return {
        "indicator": cfg.INDICATOR,
        "region": cfg.REGION,
        "type": cfg.TYPE,
        "as_of": history["Date"].iloc[-1].strftime("%Y-%m-%d"),
        "level": level,
        "change": change,
        "zscore": z,
        "direction": direction_label(
            momentum, cfg.DIRECTION_BAND, cfg.DIRECTION_LABELS
        ),
        "regime": regime,
        "market_read": market_read,
        "extreme": z is not None and abs(z) >= cfg.EXTREME_ZSCORE,
        "expectations": float(history["Expectations"].iloc[-1]),
        "current_conditions": float(history["Current Conditions"].iloc[-1]),
        "gap": gap,
        "gap_zscore": gap_z,
    }
