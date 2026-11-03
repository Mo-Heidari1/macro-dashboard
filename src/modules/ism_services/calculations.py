"""
ISM Services — calculation layer.

Thin wrappers over the shared ISM logic in src/modules/ism_common, bound to
this module's config. Same functions as ISM Manufacturing:
- summary_table(), classify(), heatmap_data(), sector_rankings()
- recompute_composite(): the Services PMI rebuilt from its four equally
  weighted components (Business Activity, New Orders, Employment, Supplier
  Deliveries)
- get_signal(): the Services PMI reading in the shared scorecard schema

Data cadence: MONTHLY. The headline starts in Jan 2008; sub-indices in
Jul 1997.
"""

import pandas as pd

from src.modules.ism_common import calculations as common
from src.modules.ism_common.calculations import merge_months  # noqa: F401 (re-export)
from src.modules.ism_services import config as cfg


def load_services_history(path: str | None = None) -> pd.DataFrame:
    """Load the committed monthly ISM Services series, sorted by date."""
    return common.load_history(cfg, path)


def load_services_sectors(path: str | None = None) -> pd.DataFrame:
    """Load the committed Services sector rankings (Category, Date, Industry, Direction, Score)."""
    return common.load_sectors(cfg, path)


def classify(value) -> str:
    """50.0 is the expansion/contraction threshold for every diffusion index."""
    return common.classify(value, cfg)


def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """Current value, classification, and MoM/YoY change for every series."""
    return common.summary_table(df, cfg)


def heatmap_data(df: pd.DataFrame, n_months: int | None = None) -> pd.DataFrame:
    """Months x series matrix (Date-indexed); n_months limits to the latest N."""
    return common.heatmap_data(df, cfg, n_months)


def sector_rankings(
    sectors_df: pd.DataFrame, date, category: str = "Services PMI"
) -> pd.DataFrame:
    """
    Growth/contraction/score per industry for a given month and category
    (the headline or Business Activity, New Orders, Employment, Deliveries,
    Inventories), strongest growth first, ties broken by Industry.
    """
    return common.sector_rankings(sectors_df, date, category)


def recompute_composite(df: pd.DataFrame) -> pd.DataFrame:
    """Services PMI rebuilt from its four 25% components vs the published value."""
    return common.recompute_composite(df, cfg)


def pmi_regime(level: float, trend: str) -> str:
    """Quadrant regime from the Services PMI level vs 50 and the momentum trend."""
    return common.pmi_regime(level, trend, cfg)


def regime_history(df: pd.DataFrame) -> pd.DataFrame:
    """Month-by-month regime with momentum hysteresis (see ism_common)."""
    return common.regime_history(df, cfg)


def peak_note(
    dates: pd.Series, values: pd.Series, trend: str, stable: bool
) -> str | None:
    """Off-peak note for the market read, or None (see ism_common)."""
    return common.peak_note(dates, values, trend, stable, cfg)


def get_signal(df: pd.DataFrame) -> dict:
    """Services PMI reading in the shared signal schema (see ism_common.get_signal)."""
    return common.get_signal(df, cfg)
