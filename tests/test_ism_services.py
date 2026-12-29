"""Tests for the ISM Services module, run on the committed data files.
The workbook cross-checks run only where the local source workbook exists."""

import datetime
import importlib.util
import os

import numpy as np
import openpyxl
import pandas as pd
import pytest

from src.core import paths
from src.core.signals import validate_signal
from src.modules.ism_manufacturing import config as mfg_cfg
from src.modules.ism_services import config as cfg
from src.modules.ism_services.calculations import (
    classify,
    get_signal,
    load_services_history,
    load_services_sectors,
    merge_months,
    recompute_composite,
    regime_history,
    sector_rankings,
    summary_table,
)

HEADLINE = cfg.SIGNAL_COL


@pytest.fixture(scope="module")
def committed() -> pd.DataFrame:
    return load_services_history()


@pytest.fixture(scope="module")
def workbook() -> str:
    path = paths.local_path(cfg.SOURCE_WORKBOOK)
    if not os.path.exists(path):
        pytest.skip("local source workbook not present")
    return path


# Partial workbook with only the months after SOURCE_WORKBOOK (local only).
UPDATE_WORKBOOK = "ISM_Services_Jul-Nov-2026_extract.xlsx"
UPDATE_MONTHS = ["2026-07-01", "2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01"]


@pytest.fixture(scope="module")
def update_workbook() -> str:
    path = paths.local_path(UPDATE_WORKBOOK)
    if not os.path.exists(path):
        pytest.skip("local update workbook not present")
    return path


def _script(name: str):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(paths.ROOT, "scripts", f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _frame(values, start="2024-01-01") -> pd.DataFrame:
    df = pd.DataFrame({"Date": pd.date_range(start, periods=len(values), freq="MS")})
    for col in cfg.SUBINDEX_COLS:
        df[col] = np.nan
    df[HEADLINE] = values
    return df


# ---------- known values (official release, via the workbook) ----------


@pytest.mark.parametrize(
    "month, col, expected",
    [
        # Oct-Nov 2026 as published in ISM's Services Report On Business
        ("2026-11-01", HEADLINE, 55.8),
        ("2026-11-01", "Business Activity", 59.4),
        ("2026-11-01", "New Orders", 61.9),
        ("2026-11-01", "Employment", 48.9),
        ("2026-11-01", "Deliveries", 52.9),
        ("2026-11-01", "Prices", 68.5),
        ("2026-10-01", HEADLINE, 54.5),
        ("2026-06-01", HEADLINE, 54.0),
        ("2026-05-01", HEADLINE, 54.5),
        ("2026-02-01", HEADLINE, 56.1),
        ("2026-01-01", HEADLINE, 53.8),
        ("2008-01-01", HEADLINE, 45.0),  # first month of the headline
        ("1997-07-01", "Business Activity", 58.6),  # first month of the sub-indices
        ("1997-07-01", "Imports", 55.6),
    ],
)
def test_known_values(committed, month, col, expected):
    assert committed.set_index("Date").loc[month, col] == pytest.approx(expected)


def test_committed_history_shape(committed):
    assert list(committed.columns) == ["Date"] + cfg.SUBINDEX_COLS
    assert committed["Date"].min() == pd.Timestamp("1997-07-01")
    assert committed["Date"].max() == pd.Timestamp("2026-11-01")
    assert committed["Date"].is_monotonic_increasing and committed["Date"].is_unique
    months = pd.date_range("1997-07-01", "2026-11-01", freq="MS")
    assert list(committed["Date"]) == list(months)  # no missing months


def test_headline_blank_before_2008(committed):
    h = committed.set_index("Date")[HEADLINE]
    assert h.loc[:"2007-12-01"].isna().all()
    assert h.loc["2008-01-01":].notna().all()


def test_dec_2015_exports_blanked_and_documented(committed):
    assert ("Exports", "2015-12-01") in cfg.BLANKED_CELLS
    exports = committed.set_index("Date")["Exports"]
    assert pd.isna(exports.loc["2015-12-01"])
    # the only blank in any sub-index
    subs = committed[cfg.SUBINDEX_COLS[1:]]
    assert int(subs.isna().sum().sum()) == len(cfg.BLANKED_CELLS)
    assert (subs.min() > 20).all()  # no other implausible values


# ---------- calculations ----------


def test_composite_weights_are_equal_quarters():
    assert cfg.PMI_WEIGHTS == {
        "Business Activity": 0.25,
        "New Orders": 0.25,
        "Employment": 0.25,
        "Deliveries": 0.25,
    }
    df = _frame([54.0])
    df[["Business Activity", "New Orders", "Employment", "Deliveries"]] = [
        [56, 54, 52, 54]
    ]
    out = recompute_composite(df).iloc[0]
    assert out[f"Recomputed {HEADLINE}"] == pytest.approx(54.0)
    assert out["Diff"] == pytest.approx(0.0)


def test_composite_tracks_published_headline(committed):
    diff = recompute_composite(committed)["Diff"].dropna()
    assert (diff.abs() <= 0.05).mean() > 0.8 and diff.abs().max() < 2


def test_summary_and_classify(committed):
    s = summary_table(committed).set_index("Sub-Index")
    assert list(s.index) == cfg.SUBINDEX_COLS
    assert s.loc[HEADLINE, "Current"] == 55.8 and s.loc[HEADLINE, "Status"] == "Growth"
    assert s.loc[HEADLINE, "MoM"] == pytest.approx(1.3)
    assert (classify(50.0), classify(49.9), classify(np.nan)) == (
        "Neutral",
        "Contraction",
        "N/A",
    )


# ---------- sectors ----------


def test_committed_sectors_from_jan_2026():
    sectors = load_services_sectors()
    assert list(sectors.columns) == [
        "Category",
        "Date",
        "Industry",
        "Direction",
        "Score",
    ]
    assert sectors["Date"].min() >= pd.Timestamp(cfg.SECTORS_START)
    months = sorted(sectors["Date"].dt.strftime("%Y-%m").unique())
    assert months == [f"2026-{m:02d}" for m in range(1, 12)]  # Jan-Nov 2026
    assert sorted(sectors["Category"].unique()) == sorted(cfg.SECTOR_LABELS.values())
    assert sectors.groupby("Date").size().eq(6 * 18).all()
    ranked = sector_rankings(sectors, "2026-06-01")
    assert len(ranked) == 18 and ranked["Score"].is_monotonic_decreasing


# ---------- signal ----------


def test_signal_schema_and_current_reading(committed):
    sig = get_signal(committed)
    assert validate_signal(sig, cfg.DIRECTION_LABELS, cfg.REGIME_LABELS) == []
    assert (sig["indicator"], sig["as_of"], sig["level"]) == (
        "ISM Services PMI",
        "2026-11-01",
        55.8,
    )
    assert (sig["regime"], sig["direction"], sig["extreme"]) == (
        "Expansion",
        "flat",
        False,
    )
    assert isinstance(sig["zscore"], float)
    assert sig["market_read"] == cfg.MARKET_READ_STABLE["Expansion"]


@pytest.mark.parametrize(
    "level, extreme",
    [(60.1, True), (60.0, False), (59.9, False), (45.0, False), (44.9, True)],
)
def test_extreme_flag_boundaries(level, extreme):
    # NEW THRESHOLD: Services flags above 60 / below 45 (Manufacturing: 55/45)
    assert (cfg.EXTREME_HIGH, cfg.EXTREME_LOW) == (60.0, 45.0)
    assert get_signal(_frame([55, 55, 55, 55, 55, level]))["extreme"] is extreme


def test_manufacturing_extreme_flag_unchanged():
    assert (mfg_cfg.EXTREME_HIGH, mfg_cfg.EXTREME_LOW) == (55.0, 45.0)


def test_other_thresholds_match_manufacturing():
    same = [
        "EXPANSION_THRESHOLD",
        "REGIME_LEVEL",
        "REGIMES",
        "DIRECTION_WINDOW",
        "DIRECTION_BAND",
        "DIRECTION_LABELS",
        "ZSCORE_WINDOW_MONTHS",
        "ZSCORE_MIN_PERIODS",
        "PEAK_WINDOW_MONTHS",
        "PEAK_NOTE_MIN_DROP",
        "PEAK_NOTES",
        "SUMMARY_LOOKBACK_MONTHS",
        "STATUS_LABELS",
        "DATA_ENTRY_FLAG",
    ]
    for name in same:
        assert getattr(cfg, name) == getattr(mfg_cfg, name), name


@pytest.mark.parametrize(
    "values, regime, direction",
    [
        ([52, 52, 52, 54, 55, 56], "Expansion", "improving"),
        ([56, 55, 54, 52, 52, 51], "Slowdown", "deteriorating"),
        ([49, 49, 48, 46, 45.5, 45.5], "Contraction", "deteriorating"),
        ([45, 45, 46, 47, 48, 49], "Recovery", "improving"),
    ],
)
def test_regime_quadrants(values, regime, direction):
    sig = get_signal(_frame(values))
    assert (sig["regime"], sig["direction"]) == (regime, direction)


def test_stable_momentum_keeps_prior_trend():
    hist = regime_history(_frame([50, 50, 50, 54, 55, 56, 55.5, 55.0, 54.6, 54.2]))
    assert hist["regime"].iloc[-1] == "Expansion" and bool(hist["stable"].iloc[-1])


def test_signal_skips_month_without_headline():
    df = _frame([53.0, 54.0, 55.0, np.nan])
    df.loc[3, "Business Activity"] = 57.0  # sub-indices typed, headline not yet
    sig = get_signal(df)
    assert sig["as_of"] == "2024-03-01" and sig["level"] == 55.0


# ---------- import path (same as Manufacturing) ----------


def test_extract_reads_services_sector_layout():
    # Services workbook: category label in column A, months from column B.
    extract_ism = _script("extract_ism")
    ws = openpyxl.Workbook().active
    ws["A3"], ws["B3"] = "ISM Non-Manuf", datetime.datetime(2026, 1, 1)
    ws["D3"] = datetime.datetime(2026, 2, 1)
    ws["A5"], ws["B5"], ws["C5"] = "Retail Trade", "Growth", 8
    ws["D5"], ws["E5"] = "Contraction", -3
    out = extract_ism.extract_sectors(ws, cfg)
    assert out["Category"].unique().tolist() == ["Services PMI"]
    assert out["Date"].dt.strftime("%Y-%m").tolist() == ["2026-01", "2026-02"]
    assert out["Score"].tolist() == [8, -3]


def test_monthly_import_adds_new_months_without_touching_history(committed):
    new_month = committed["Date"].max() + pd.DateOffset(months=1)
    nxt = committed.iloc[[-1]].copy()
    nxt["Date"] = new_month
    nxt[HEADLINE] = 52.0
    incoming = pd.concat([committed, nxt], ignore_index=True)
    merged, report = merge_months(
        committed, incoming, ["Date"], cfg.SUBINDEX_COLS, [new_month]
    )
    assert len(merged) == len(committed) + 1
    assert merged.iloc[-1][HEADLINE] == 52.0
    pd.testing.assert_frame_equal(merged.iloc[:-1], committed)
    assert report["kind"].tolist() == ["imported"]


def test_update_script_targets_services_file(tmp_path, committed):
    update_ism = _script("update_ism")
    args, module = update_ism.parse_args(
        ["--module", "services", "--date", "2026-12-01", "--services-pmi", "52.4"]
    )
    assert module is cfg and args.services_pmi == 52.4
    assert "business_activity" in update_ism.flag_names(cfg)
    target = tmp_path / "services.csv"
    committed.to_csv(target, index=False)
    update_ism.update(update_ism.values_from_args(args, cfg), cfg, str(target))
    out = pd.read_csv(target, parse_dates=["Date"])
    assert len(out) == len(committed) + 1 and out.iloc[-1][HEADLINE] == 52.4


# ---------- workbook cross-check ----------


def test_committed_files_match_workbook(workbook, committed):
    validate = _script("validate_ism")
    series, bad = validate.compare_series(workbook, committed, cfg)
    assert series["mismatches"].sum() == 0 and not bad
    only_wb = series.set_index("series")["only in workbook"]
    assert only_wb.to_dict() == {
        c: int(c == "Exports") for c in cfg.SUBINDEX_COLS
    }  # just the blanked Dec 2015 cell
    # the months after the workbook come from the update workbook (test below)
    assert (series["only in csv"] == len(UPDATE_MONTHS)).all()
    cells, hm_bad, _ = validate.compare_heatmap(workbook, committed, cfg)
    assert cells > 1000 and hm_bad == 0
    wb_s, _ = validate.read_sectors(workbook, cfg)
    wb_s = wb_s[wb_s["Date"] >= pd.Timestamp(cfg.SECTORS_START)]
    m = wb_s.merge(load_services_sectors(), on=["Category", "Date", "Industry"])
    assert len(m) == len(wb_s) == 648
    assert (m["Direction_x"] == m["Direction_y"]).all()
    assert (m["Score_x"] == m["Score_y"]).all()


def test_reextracting_workbooks_reproduces_committed_files(
    workbook, update_workbook, committed
):
    # the full workbook (to Jun 2026) plus the update workbook's Jul-Nov 2026,
    # merged with merge_months exactly as imported, give the committed files
    extract_ism = _script("extract_ism")
    months = pd.to_datetime(UPDATE_MONTHS).tolist()
    start = pd.Timestamp(cfg.SECTORS_START)
    history, sectors = extract_ism.extract_workbook(workbook, cfg)
    new_history, new_sectors = extract_ism.extract_workbook(update_workbook, cfg)
    history, _ = merge_months(history, new_history, ["Date"], cfg.SUBINDEX_COLS, months)
    sectors, _ = merge_months(
        sectors[sectors["Date"] >= start].reset_index(drop=True),
        new_sectors[new_sectors["Date"] >= start],
        ["Category", "Industry", "Date"],
        ["Direction", "Score"],
        months,
    )
    pd.testing.assert_frame_equal(history, committed)
    pd.testing.assert_frame_equal(sectors, load_services_sectors())


def test_update_workbook_months_match_committed_files(update_workbook, committed):
    validate = _script("validate_ism")
    series, bad = validate.compare_series(update_workbook, committed, cfg)
    assert series["mismatches"].sum() == 0 and not bad
    assert (series["compared"] == len(UPDATE_MONTHS)).all()
    wb_s, _ = validate.read_sectors(update_workbook, cfg)
    m = wb_s.merge(load_services_sectors(), on=["Category", "Date", "Industry"])
    assert len(m) == len(wb_s) == 5 * 6 * 18
    assert (m["Direction_x"] == m["Direction_y"]).all()
    assert (m["Score_x"] == m["Score_y"]).all()
