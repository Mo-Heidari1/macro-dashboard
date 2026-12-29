"""COT Positioning (module 14): stored data, calculations, signal, page and docs."""

import os

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.core import paths
from src.core.loaders import parse_cftc_report, read_cftc_zip
from src.core.signals import validate_signal
from src.core.transforms import zscore_last
from src.modules.cot import calculations as calc
from src.modules.cot import config as cfg

PAGE = os.path.join(paths.ROOT, "pages", "5_COT_Positioning.py")
CACHE_2026 = os.path.join(
    paths.DATA_LOCAL, cfg.CACHE_SUBFOLDER, "com_disagg_txt_2026.zip"
)


@pytest.fixture(scope="module")
def stored() -> pd.DataFrame:
    return calc.load_history()


def _row(df, date, market):
    r = df[(df["Date"] == pd.Timestamp(date)) & (df["Market"] == market)]
    assert len(r) == 1
    return r.iloc[0]


def _synthetic(net: list[float], gross: float = 100.0, start: str = "2020-01-07"):
    """One market ("Gold") with weekly Tuesday reports: net % OI as given,
    gross % OI fixed, open interest 100,000."""
    oi = 100_000
    longs = [round((gross + n) / 2 * oi / 100) for n in net]
    shorts = [round((gross - n) / 2 * oi / 100) for n in net]
    dates = pd.date_range(start, periods=len(net), freq="7D")
    return pd.DataFrame(
        {
            "Date": dates,
            "Market": "Gold",
            "Code": cfg.MARKETS["Gold"]["code"],
            "OpenInterest": oi,
            "ManagerLongs": longs,
            "ManagerShorts": shorts,
        }
    )


# ---------- stored data: known values from CFTC releases ----------


def test_known_values_from_cftc_reports(stored):
    # first and latest Disaggregated F&O Combined reports, managed money
    gold = _row(stored, "2006-06-13", "Gold")
    assert (gold.OpenInterest, gold.ManagerLongs, gold.ManagerShorts) == (
        382474,
        103211,
        30916,
    )
    wti = _row(stored, "2026-12-21", "Crude Oil WTI")
    assert wti.Code == "067651"  # NYMEX, not ICE 067411
    assert (wti.OpenInterest, wti.ManagerLongs, wti.ManagerShorts) == (
        2277455,
        146366,
        95700,
    )
    gold = _row(stored, "2026-12-21", "Gold")
    assert (gold.OpenInterest, gold.ManagerLongs, gold.ManagerShorts) == (
        533625,
        130370,
        23671,
    )


def test_net_pct_oi_formula(stored):
    gold = calc.add_ratios(stored[stored["Market"] == "Gold"]).iloc[-1]
    assert gold[cfg.NET_COL] == pytest.approx((130370 - 23671) / 533625 * 100)
    assert gold[cfg.GROSS_COL] == pytest.approx((130370 + 23671) / 533625 * 100)


def test_stored_csv_shape_and_contracts(stored):
    path = calc.history_path()
    assert os.path.getsize(path) < 1_000_000
    assert list(pd.read_csv(path, nrows=0).columns) == cfg.COLUMNS
    codes = stored.groupby("Market")["Code"].unique()
    for market, spec in cfg.MARKETS.items():
        assert list(codes[market]) == [spec["code"]]  # one fixed contract each
    assert stored.loc[stored["Market"] == "Crude Oil Brent", "Date"].min() == (
        pd.Timestamp("2011-03-08")
    )
    assert stored["Date"].min() == pd.Timestamp("2006-06-13")


def test_stored_csv_quality(stored):
    q = calc.quality_report(stored)
    assert q["duplicate market-dates"] == 0
    assert q["missing values"] == 0
    assert q["negative values"] == 0
    assert q["longs + shorts above OI"] == 0
    # weeks CFTC did not publish the contract (as in the workbook's blank runs)
    assert q["weeks with no report"]["Steel"] == 58
    assert q["weeks with no report"]["Aluminium"] == 5
    assert all(
        q["weeks with no report"][m] == 0
        for m in ("Gold", "Silver", "Copper", "Crude Oil WTI", "Natural Gas")
    )
    # two reports in a week only since CFTC moved to twice-weekly data
    assert all(w >= "2026-12" for w in q["weeks with two or more reports"])


@pytest.mark.skipif(not os.path.exists(CACHE_2026), reason="CFTC cache not present")
def test_stored_2026_equals_the_cftc_annual_file(stored):
    with open(CACHE_2026, "rb") as f:
        report = parse_cftc_report(read_cftc_zip(f.read()), cfg.CFTC_FIELDS)
    cftc = calc.from_cftc(report)
    ours = stored[stored["Date"].dt.year == 2026]
    counts, bad = calc.compare_values(ours, cftc, ["Date", "Market"], cfg.VALUE_COLS)
    assert counts["mismatches"] == 0 and bad.empty
    assert counts["only in ours"] == 0 and counts["only in source"] == 0


# ---------- parsing and merging ----------


def test_parse_cftc_report_reads_file_and_api_columns():
    file_cols = pd.DataFrame(
        {
            "Market_and_Exchange_Names": ["GOLD - COMMODITY EXCHANGE INC."],
            "Report_Date_as_YYYY-MM-DD": ["2026-12-21"],
            "CFTC_Contract_Market_Code": ["088691 "],
            "Open_Interest_All": [" 533625"],
            "M_Money_Positions_Long_All": ["130370"],
            "M_Money_Positions_Short_All": ["23671"],
        }
    )
    api_cols = pd.DataFrame(
        {
            "report_date_as_yyyy_mm_dd": ["2026-12-21T00:00:00.000"],
            "cftc_contract_market_code": ["067651"],
            "open_interest_all": ["2277455"],
            "m_money_positions_long_all": ["146366"],
            "m_money_positions_short_all": ["95700"],
        }
    )
    for raw, code in ((file_cols, "088691"), (api_cols, "067651")):
        out = parse_cftc_report(raw, cfg.CFTC_FIELDS)
        assert out["Code"].iloc[0] == code  # text, leading zero kept
        assert out["Date"].iloc[0] == pd.Timestamp("2026-12-21")
        assert out["OpenInterest"].dtype.kind in "if"


def test_from_cftc_keeps_fixed_codes_and_start_dates():
    report = pd.DataFrame(
        {
            "Date": pd.to_datetime(
                ["2010-01-05", "2011-03-08", "2011-03-08", "2011-03-08"]
            ),
            "Code": ["06765T", "06765T", "06765J", "067411"],
            "OpenInterest": [10, 20, 30, 40],
            "ManagerLongs": [1, 2, 3, 4],
            "ManagerShorts": [1, 2, 3, 4],
        }
    )
    out = calc.from_cftc(report)
    # Brent Last Day only from its start; Brent Financial and ICE WTI never
    assert out[["Date", "Market", "Code"]].values.tolist() == [
        [pd.Timestamp("2011-03-08"), "Crude Oil Brent", "06765T"]
    ]


def test_merge_reports_appends_and_lists_revisions():
    history = _synthetic([5.0, 6.0])
    fresh = _synthetic([6.0, 7.0], start="2020-01-14")
    fresh.loc[0, "ManagerLongs"] += 10  # CFTC revised the second week
    merged, revisions = calc.merge_reports(history, fresh)
    assert len(merged) == 3
    assert not merged.duplicated(["Date", "Market"]).any()
    assert revisions[["Date", "Field"]].values.tolist() == [
        [pd.Timestamp("2020-01-14"), "ManagerLongs"]
    ]
    assert merged.loc[1, "ManagerLongs"] == fresh.loc[0, "ManagerLongs"]


def test_identify_contracts_matches_all_three_values_not_names():
    report = pd.DataFrame(
        {
            "Date": pd.Timestamp("2026-07-21"),
            # two Brent-like contracts, close in size; and an exact twin
            "Code": ["06765T", "06765J", "AAAAAA", "BBBBBB"],
            "OpenInterest": [1000, 1000, 500, 500],
            "ManagerLongs": [100, 100, 50, 50],
            "ManagerShorts": [80, 81, 40, 40],
        }
    )
    target = pd.DataFrame(
        {
            "Date": pd.Timestamp("2026-07-21"),
            "Market": ["Crude Oil Brent", "X", "Y"],
            "OpenInterest": [1000, 500, 999],
            "ManagerLongs": [100, 50, 100],
            "ManagerShorts": [81, 40, 80],
        }
    )
    codes = calc.identify_contracts(target, report)["Codes"].tolist()
    assert codes == [("06765J",), ("AAAAAA", "BBBBBB"), ()]


# ---------- weekly series, percentile, z-score, labels ----------


def test_twice_weekly_reports_keep_the_latest_in_each_week():
    df = _synthetic([1.0, 2.0, 3.0], start="2026-11-30")  # Mondays
    extra = _synthetic([9.0], start="2026-12-16")  # Wednesday, same week as 12-14
    wk = calc.weekly(pd.concat([df, extra], ignore_index=True))
    assert wk["Date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2026-11-30",
        "2026-12-07",
        "2026-12-16",
    ]
    assert wk[cfg.NET_COL].round(6).tolist() == [1.0, 2.0, 9.0]


def test_four_week_change_across_a_holiday_shifted_report():
    df = _synthetic([0.0, 1.0, 2.0, 3.0, 4.0, 10.0])
    df.loc[5, "Date"] -= pd.Timedelta(days=1)  # Monday report (Tuesday holiday)
    hist = calc.signal_history(df, "Gold")
    assert hist["Change"].iloc[-1] == pytest.approx(10.0 - 1.0)
    assert hist["Date"].iloc[-1].day_name() == "Monday"


def test_midrank_percentile_is_symmetric():
    window = np.arange(1, 157, dtype=float)
    assert calc.midrank_percentile(window) == pytest.approx(100 * 155.5 / 156)
    assert calc.midrank_percentile(window[::-1]) == pytest.approx(100 * 0.5 / 156)
    with_gap = np.array([1.0, np.nan, 3.0, 2.0])
    assert calc.midrank_percentile(with_gap) == pytest.approx(100 * 1.5 / 3)


def test_crowded_long_and_short_at_the_window_extremes():
    rng = np.random.default_rng(0)
    base = list(rng.normal(0, 5, 200))
    sig = calc.get_signal(_synthetic(base + [40.0]), "Gold")
    assert sig["regime"] == "crowded long" and sig["extreme"] is True
    sig = calc.get_signal(_synthetic(base + [-40.0]), "Gold")
    assert sig["regime"] == "crowded short" and sig["extreme"] is True
    sig = calc.get_signal(_synthetic(base + [float(np.median(base[-155:]))]), "Gold")
    assert sig["regime"] == "neutral" and sig["extreme"] is False


def test_zscore_uses_the_trailing_156_weeks():
    rng = np.random.default_rng(1)
    net = list(rng.normal(0, 5, 300))
    df = _synthetic(net)
    hist = calc.signal_history(df, "Gold")
    expected = zscore_last(calc.weekly(df)[cfg.NET_COL].tail(cfg.WINDOW_WEEKS))
    assert hist["Z"].iloc[-1] == pytest.approx(expected)
    assert calc.get_signal(df, "Gold")["zscore"] == round(expected, 2)


def test_minimum_history_rule():
    short = calc.get_signal(_synthetic([1.0] * 102 + [50.0]), "Gold")
    assert short["regime"] == "insufficient history"
    assert short["zscore"] is None and short["extreme"] is False
    enough = calc.get_signal(
        _synthetic([float(i % 7) for i in range(103)] + [50.0]), "Gold"
    )
    assert enough["regime"] == "crowded long"  # 104 weeks: labelled


def test_thin_market_gets_no_crowded_label():
    rng = np.random.default_rng(2)
    net = list(rng.normal(0, 1, 200)) + [5.0]
    sig = calc.get_signal(_synthetic(net, gross=8.0), "Gold")
    assert sig["regime"] == "thin market" and sig["extreme"] is False
    sig = calc.get_signal(_synthetic(net, gross=12.0), "Gold")
    assert sig["regime"] == "crowded long"


def test_data_gap_walks_back_to_the_last_complete_week():
    df = _synthetic([float(i % 9) for i in range(160)])
    gap = df.iloc[[-1]].copy()
    df = df.iloc[:-1]
    gap["ManagerShorts"] = np.nan  # latest report incomplete
    sig = calc.get_signal(pd.concat([df, gap], ignore_index=True), "Gold")
    assert sig["as_of"] == df["Date"].iloc[-1].strftime("%Y-%m-%d")


def test_get_signal_schema_for_every_market(stored):
    signals = calc.get_signals(stored)
    assert len(signals) == len(cfg.MARKETS)
    for sig in signals:
        problems = validate_signal(sig, cfg.DIRECTION_LABELS, cfg.REGIME_LABELS)
        assert problems == [], (sig["indicator"], problems)
        assert sig["region"] == "Global" and sig["type"] == "leading"
        assert sig["as_of"] == "2026-12-21"


def test_summary_table_reports_thin_status_for_all_markets(stored):
    table = calc.summary_table(stored)
    assert table["Market"].tolist() == list(cfg.MARKETS)
    thin = table["MM gross % OI (3y avg)"] < cfg.THIN_GROSS_PCT
    assert (table.loc[thin, "Position"] == "thin market").all()
    assert (table.loc[~thin, "Position"] != "thin market").all()


def test_thresholds_live_in_config():
    assert (cfg.WINDOW_WEEKS, cfg.MIN_WEEKS, cfg.CHANGE_WEEKS) == (156, 104, 4)
    assert (cfg.CROWDED_LONG_PCTILE, cfg.CROWDED_SHORT_PCTILE) == (90.0, 10.0)
    assert (cfg.THIN_GROSS_PCT, cfg.DIRECTION_BAND) == (10.0, 2.0)


# ---------- page and docs ----------


def _page() -> AppTest:
    at = AppTest.from_file(PAGE, default_timeout=120)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def test_page_states_source_contracts_and_as_of():
    at = _page()
    captions = [c.value for c in at.caption]
    assert f"Source: {cfg.SOURCE}" in captions
    text = " ".join(captions)
    assert "As of 2026-12-21" in text
    for phrase in (
        "NYMEX Light Sweet Crude",
        "Brent Last Day",
        "ULSD",
        "NYMEX to COMEX",
    ):
        assert phrase in text
    labels = [m.label for m in at.metric]
    assert "Position (3y)" in labels and "Z-score vs 3y" in labels


def test_page_has_no_recession_shading_and_no_cftc_seal():
    at = _page()
    plots = at.get("plotly_chart")
    assert len(plots) == 2
    for chart in plots:
        spec = chart.proto.spec
        assert '"vrect"' not in spec and '"type":"rect"' not in spec.replace(" ", "")
    with open(PAGE, encoding="utf-8") as f:
        source = f.read()
    assert "recessions" not in source and "st.image" not in source


def test_source_line_in_docs():
    for doc in ("README.md", os.path.join("data", "README.md")):
        with open(os.path.join(paths.ROOT, doc), encoding="utf-8") as f:
            text = f.read()
        assert cfg.SOURCE in " ".join(text.split()), doc
