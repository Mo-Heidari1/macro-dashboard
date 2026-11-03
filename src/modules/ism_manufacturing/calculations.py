"""
ISM Manufacturing — calculation layer.

Thin wrappers over the shared ISM logic in src/modules/ism_common, bound to
this module's config (series, thresholds, labels):
- summary_table(): current value + MoM/YoY change per sub-index
- classify(): growth (>50) / contraction (<50) / neutral (=50) — the
  expansion/contraction convention that applies to every diffusion index,
  not just the headline PMI.
- heatmap_data(): the Heat Map Summary sheet's shape (months x sub-indices),
  ready for a diverging-colorscale Plotly heatmap centered on 50.
- sector_rankings(): growth/contraction/score per industry for a given
  month and category, from the Sectors sheet.
- recompute_pmi_from_subindices(): reconstructs headline PMI from its five
  weighted components, as a validation + "how the composite works" check.
and get_signal(): the headline PMI reading in the shared scorecard schema.

Data cadence: MONTHLY (one row per month) — unlike the weekly yields data,
there's no WoW/QoQ distinction here, so only MoM and YoY are computed.
"""

import pandas as pd

from src.modules.ism_common import calculations as common
from src.modules.ism_common.calculations import merge_months  # noqa: F401 (re-export)
from src.modules.ism_manufacturing import config as cfg


def load_ism_history(path: str | None = None) -> pd.DataFrame:
    """Load the committed monthly ISM sub-index series, sorted by date."""
    return common.load_history(cfg, path)


def load_ism_sectors(path: str | None = None) -> pd.DataFrame:
    """Load the long-format sector growth/contraction data (Category, Date, Industry, Direction, Score)."""
    return common.load_sectors(cfg, path)


def classify(value) -> str:
    """50.0 is the expansion/contraction threshold for every diffusion index here."""
    return common.classify(value, cfg)


def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """
    Current value, classification, and MoM/YoY change for every sub-index,
    each from its own last published month (dated in "As of").
    """
    return common.summary_table(df, cfg)


def heatmap_data(df: pd.DataFrame, n_months: int | None = None) -> pd.DataFrame:
    """Months x sub-indices matrix (Date-indexed); n_months limits to the latest N."""
    return common.heatmap_data(df, cfg, n_months)


def sector_rankings(
    sectors_df: pd.DataFrame, date, category: str = "PMI"
) -> pd.DataFrame:
    """
    Growth/contraction/score per industry for a given month and category
    (headline 'PMI' or one of the sub-indices ISM publishes a breakdown
    for: New Orders, Production, Employment, Deliveries, Inventories,
    Customer Inventories). Sorted by Score descending (strongest growth first),
    ties broken alphabetically by Industry so the order is deterministic.
    """
    return common.sector_rankings(sectors_df, date, category)


def recompute_pmi_from_subindices(df: pd.DataFrame) -> pd.DataFrame:
    """
    Reconstructs headline PMI from its five weighted components
    (New Orders 30%, Production 25%, Employment 20%, Supplier Deliveries
    15%, Inventories 10%) and compares to the published headline PMI.

    This won't match exactly — ISM applies seasonal adjustment on top of
    the simple weighted sum — but it's close, and shows how the composite
    is built.
    """
    return common.recompute_composite(df, cfg)


def pmi_regime(level: float, trend: str) -> str:
    """Quadrant regime from the PMI level vs 50 and the momentum trend."""
    return common.pmi_regime(level, trend, cfg)


def regime_history(df: pd.DataFrame) -> pd.DataFrame:
    """
    Month-by-month PMI regime with hysteresis: Date, level, momentum (3m
    average vs prior 3m average), stable (momentum inside ±DIRECTION_BAND),
    trend and regime. A stable month keeps the prior month's trend.
    """
    return common.regime_history(df, cfg)


def peak_note(
    dates: pd.Series, values: pd.Series, trend: str, stable: bool
) -> str | None:
    """
    Sentence noting that the latest value is at least PEAK_NOTE_MIN_DROP
    below its high of the last PEAK_WINDOW_MONTHS observations (e.g.
    "3-month average rising, but off the July peak (55.6)."). None for a
    new high or a smaller pullback.
    """
    return common.peak_note(dates, values, trend, stable, cfg)


def get_signal(df: pd.DataFrame) -> dict:
    """
    Headline PMI reading in the shared signal schema, as of the last month
    with PMI populated. Change is MoM; direction and regime use the 3-month
    average vs the prior 3-month average, and inside the ±1.0 band the
    regime keeps the prior month's trend (see regime_history); z-score is
    vs the trailing ZSCORE_WINDOW_MONTHS. market_read is prefixed with
    peak_note() when the PMI is below its recent high.
    """
    return common.get_signal(df, cfg)
