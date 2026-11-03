"""
Shared calculations for the ISM diffusion-index modules (Manufacturing and
Services). Every function takes the module's config (`cfg`), which supplies
the series names, thresholds and labels; nothing here is module-specific.

- summary_table(): current value + MoM/YoY change per sub-index
- classify(): growth (>50) / contraction (<50) / neutral (=50)
- heatmap_data(): months x sub-indices matrix for a heatmap centred on 50
- sector_rankings(): growth/contraction/score per industry for a month
- recompute_composite(): the headline rebuilt from its weighted components
- regime_history() / get_signal(): quadrant regime with momentum hysteresis
- merge_months(): re-exported from src/core/monthly_import.py

Data cadence: MONTHLY (one row per month), so only MoM and YoY are computed.
"""

from types import ModuleType

import pandas as pd

from src.core import paths
from src.core.monthly_import import merge_months  # noqa: F401 (re-export)
from src.core.signals import direction_label
from src.core.transforms import (
    change_over,
    last_complete_row,
    last_valid,
    rolling_mean_change,
    zscore_last,
)


def load_history(cfg: ModuleType, path: str | None = None) -> pd.DataFrame:
    """Load the committed monthly sub-index series, sorted by date."""
    if path is None:
        path = paths.dataset_path(cfg.DATA_FOLDER, cfg.HISTORY_FILE)
    df = pd.read_csv(path, parse_dates=["Date"])
    return df.sort_values("Date").reset_index(drop=True)


def load_sectors(cfg: ModuleType, path: str | None = None) -> pd.DataFrame:
    """Load the long-format sector rankings (Category, Date, Industry, Direction, Score)."""
    if path is None:
        path = paths.dataset_path(cfg.DATA_FOLDER, cfg.SECTORS_FILE)
    return pd.read_csv(path, parse_dates=["Date"])


def classify(value, cfg: ModuleType) -> str:
    """50.0 is the expansion/contraction threshold for every diffusion index."""
    if pd.isna(value):
        return cfg.STATUS_LABELS["missing"]
    if value > cfg.EXPANSION_THRESHOLD:
        return cfg.STATUS_LABELS["above"]
    if value < cfg.EXPANSION_THRESHOLD:
        return cfg.STATUS_LABELS["below"]
    return cfg.STATUS_LABELS["at"]


def summary_table(df: pd.DataFrame, cfg: ModuleType) -> pd.DataFrame:
    """
    Current value, classification, and MoM/YoY change for every sub-index,
    each from its own last published month (dated in "As of").
    """
    out = []
    for col in cfg.SUBINDEX_COLS:
        last = last_valid(df, col)
        cur = last[1] if last else None
        out.append(
            {
                "Sub-Index": col,
                "As of": last[0].strftime("%Y-%m-%d") if last else None,
                "Current": cur,
                "Status": classify(cur, cfg),
                **{
                    label: change_over(df, col, pd.DateOffset(months=months))
                    for label, months in cfg.SUMMARY_LOOKBACK_MONTHS.items()
                },
            }
        )
    return pd.DataFrame(out)


def heatmap_data(
    df: pd.DataFrame, cfg: ModuleType, n_months: int | None = None
) -> pd.DataFrame:
    """
    Months x sub-indices matrix (Date-indexed) for a Plotly heatmap with a
    diverging colorscale centred on 50. Pass n_months to limit to the most
    recent N months (default: all).
    """
    out = df.set_index("Date")[cfg.SUBINDEX_COLS]
    if n_months is not None:
        out = out.tail(n_months)
    return out


def sector_rankings(sectors_df: pd.DataFrame, date, category: str) -> pd.DataFrame:
    """
    Growth/contraction/score per industry for a given month and category.
    Sorted by Score descending (strongest growth first), ties broken
    alphabetically by Industry so the order is deterministic.
    """
    date = pd.Timestamp(date)
    out = sectors_df[
        (sectors_df["Date"] == date) & (sectors_df["Category"] == category)
    ]
    return (
        out[["Industry", "Direction", "Score"]]
        .sort_values(["Score", "Industry"], ascending=[False, True], kind="stable")
        .reset_index(drop=True)
    )


def recompute_composite(df: pd.DataFrame, cfg: ModuleType) -> pd.DataFrame:
    """
    Rebuilds the headline from its weighted components (cfg.PMI_WEIGHTS) and
    compares it with the published headline. It won't match exactly (ISM
    seasonally adjusts on top of the simple weighted sum), but it's close,
    and shows how the composite is built.
    """
    col = cfg.SIGNAL_COL
    recomputed = f"Recomputed {col}"
    out = df[["Date", col]].copy()
    out[recomputed] = sum(df[c] * w for c, w in cfg.PMI_WEIGHTS.items())
    out[recomputed] = out[recomputed].round(2)
    out["Diff"] = (out[col] - out[recomputed]).round(2)
    return out


def pmi_regime(level: float, trend: str, cfg: ModuleType) -> str:
    """Quadrant regime from the headline level vs 50 and the momentum trend."""
    side = "above" if level >= cfg.REGIME_LEVEL else "below"
    return cfg.REGIMES[(side, trend)]


def regime_history(df: pd.DataFrame, cfg: ModuleType) -> pd.DataFrame:
    """
    Month-by-month regime with hysteresis: Date, level, momentum (3m
    average vs prior 3m average), stable (momentum inside ±DIRECTION_BAND),
    trend and regime. A stable month keeps the prior month's trend.
    """
    col = cfg.SIGNAL_COL
    out = df[["Date", col]].dropna().reset_index(drop=True)
    out = out.rename(columns={col: "level"})
    out["momentum"] = rolling_mean_change(out["level"], cfg.DIRECTION_WINDOW).round(4)
    stables, trends, prior = [], [], None
    for m in out["momentum"]:
        stable = bool(pd.isna(m) or abs(m) <= cfg.DIRECTION_BAND)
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
    out["stable"] = stables
    out["trend"] = trends
    out["regime"] = [
        pmi_regime(lv, t, cfg) for lv, t in zip(out["level"], out["trend"])
    ]
    return out


def peak_note(
    dates: pd.Series, values: pd.Series, trend: str, stable: bool, cfg: ModuleType
) -> str | None:
    """
    Sentence noting that the latest value is at least PEAK_NOTE_MIN_DROP
    below its high of the last PEAK_WINDOW_MONTHS observations (e.g.
    "3-month average rising, but off the July peak (55.6)."). None for a
    new high or a smaller pullback.
    """
    window = pd.Series(values.to_numpy(), index=pd.to_datetime(dates.to_numpy()))
    window = window.dropna().tail(cfg.PEAK_WINDOW_MONTHS)
    if window.empty:
        return None
    peak = window.max()
    drop = round(peak - window.iloc[-1], 6)  # avoid float noise at the cut
    if drop < cfg.PEAK_NOTE_MIN_DROP:
        return None
    peak_date = window[window == peak].index[-1]  # most recent if tied
    as_of = window.index[-1]
    month = f"{peak_date:%B}" if peak_date.year == as_of.year else f"{peak_date:%B %Y}"
    template = cfg.PEAK_NOTES["stable" if stable else trend]
    return template.format(month=month, peak=peak)


def get_signal(df: pd.DataFrame, cfg: ModuleType) -> dict:
    """
    Headline reading in the shared signal schema, as of the last month with
    the headline populated. Change is MoM; direction and regime use the
    3-month average vs the prior 3-month average, and inside the ±band the
    regime keeps the prior month's trend (see regime_history); z-score is
    vs the trailing ZSCORE_WINDOW_MONTHS. market_read is prefixed with
    peak_note() when the headline is below its recent high.
    """
    col = cfg.SIGNAL_COL
    i = last_complete_row(df, [col])
    if i is None:
        raise ValueError(f"No row has {col} populated")
    history = df.iloc[: i + 1]
    series = history[col].dropna()
    level = float(series.iloc[-1])

    change = round(level - float(series.iloc[-2]), 4) if len(series) > 1 else None
    latest = regime_history(history, cfg).iloc[-1]
    momentum = None if pd.isna(latest["momentum"]) else float(latest["momentum"])
    z = zscore_last(series.tail(cfg.ZSCORE_WINDOW_MONTHS), cfg.ZSCORE_MIN_PERIODS)

    regime = latest["regime"]
    reads = cfg.MARKET_READ_STABLE if latest["stable"] else cfg.MARKET_READ
    note = peak_note(
        history["Date"], history[col], latest["trend"], latest["stable"], cfg
    )
    market_read = reads[regime] if note is None else f"{note} {reads[regime]}"
    return {
        "indicator": cfg.INDICATOR,
        "region": cfg.REGION,
        "type": cfg.TYPE,
        "as_of": history["Date"].iloc[-1].strftime("%Y-%m-%d"),
        "level": level,
        "change": change,
        "zscore": None if z is None else round(z, 2),
        "direction": direction_label(
            momentum, cfg.DIRECTION_BAND, cfg.DIRECTION_LABELS
        ),
        "regime": regime,
        "market_read": market_read,
        "extreme": level > cfg.EXTREME_HIGH or level < cfg.EXTREME_LOW,
    }
