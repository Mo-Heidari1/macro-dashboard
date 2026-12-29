"""
Tests for the UMich Consumer Sentiment module.

The calculation tests run on synthetic data. The real-data checks read the
committed history (data/umcsi/, published with permission from the
University of Michigan); the cross-checks against UMich's raw tables and
the workbook read data/local/ and are skipped when those files are missing
(as in a clean clone).
"""

import importlib.util
import os
import subprocess

import numpy as np
import pandas as pd
import pytest

from src.core import paths
from src.core.signals import validate_signal
from src.modules.umcsi import calculations as calc
from src.modules.umcsi import config as cfg

COLS = cfg.SERIES_COLS


def synthetic(n: int = 150, start: str = "2000-01-01") -> pd.DataFrame:
    """Smooth, made-up monthly series in the UMCSI layout (not real data)."""
    t = np.arange(n)
    return pd.DataFrame(
        {
            "Date": pd.date_range(start, periods=n, freq="MS"),
            "Sentiment": (80 + 10 * np.sin(t / 9)).round(1),
            "Expectations": (72 + 9 * np.sin(t / 9)).round(1),
            "Current Conditions": (90 + 8 * np.cos(t / 11)).round(1),
        }
    )


def frame(sentiment, expectations=None, current=None) -> pd.DataFrame:
    """Monthly frame from explicit headline values (sub-indices default flat)."""
    n = len(sentiment)
    return pd.DataFrame(
        {
            "Date": pd.date_range("2010-01-01", periods=n, freq="MS"),
            "Sentiment": sentiment,
            "Expectations": expectations if expectations is not None else [70.0] * n,
            "Current Conditions": current if current is not None else [80.0] * n,
        }
    )


def _load_script(name: str):
    path = os.path.join(paths.ROOT, "scripts", f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------- parsing the sources ----------


def test_parse_workbook_dates_empty_months_and_preliminary_cells():
    month, other = next(iter(cfg.PRELIMINARY_CELLS))[1], "1999-12-31"
    raw = pd.DataFrame(
        {
            "Date": pd.to_datetime(
                [other, pd.Timestamp(month) + pd.offsets.MonthEnd(0), "2030-01-31"]
            ),
            "UMCSI": [1.0, 2.0, None],
            "UMCSI Change": [None, 1.0, None],
            "Expectations Index": [3.0, 4.0, None],
            "Current Conditions Index": [5.0, 6.0, None],
            "Unnamed: 9": [None, 0, None],  # stray cell beside the data
        }
    )
    out = calc.parse_workbook(raw)
    assert list(out.columns) == ["Date", *COLS]
    assert list(out["Date"]) == [pd.Timestamp("1999-12-01"), pd.Timestamp(month)]
    blanked = [c for c, m in cfg.PRELIMINARY_CELLS if m == month]
    assert out.loc[1, blanked].isna().all()  # blanked, but the month is kept
    as_typed = calc.parse_workbook(raw, blank_preliminary=False)
    assert as_typed.loc[1, COLS].notna().all()


def test_every_preliminary_cell_of_one_month_keeps_the_month():
    """A month with all three cells blanked must stay, so the final can fill it."""
    months = pd.Series([m for _, m in cfg.PRELIMINARY_CELLS]).value_counts()
    full = months[months == len(COLS)].index[0]
    raw = pd.DataFrame(
        {
            "Date": [pd.Timestamp(full) + pd.offsets.MonthEnd(0)],
            "UMCSI": [1.0],
            "Expectations Index": [2.0],
            "Current Conditions Index": [3.0],
        }
    )
    out = calc.parse_workbook(raw)
    assert list(out["Date"]) == [pd.Timestamp(full)]
    assert out[COLS].isna().all(axis=None)


def test_parse_umich_merges_tables_from_start():
    tables = {
        "tbmics.csv": pd.DataFrame(
            {
                "Month": ["November", "January", "February"],
                "YYYY": [1952, 1978, 1978],
                "ICS_ALL": [1.0, 2.0, 3.0],
            }
        ),
        "tbmiccice.csv": pd.DataFrame(
            {
                "Month": ["May", "January", "February "],
                "YYYY": [1951, 1978, 1978],
                "ICC": [9.0, 4.0, 5.0],
                "ICE": [None, 6.0, 7.0],
            }
        ),
    }
    out = calc.parse_umich(tables)
    assert list(out["Date"]) == [pd.Timestamp("1978-01-01"), pd.Timestamp("1978-02-01")]
    assert out.iloc[1][COLS].tolist() == [3.0, 7.0, 5.0]


def test_incomplete_months_and_add_month():
    df = synthetic(5)
    df.loc[4, "Expectations"] = None
    months = [df["Date"].iloc[3], df["Date"].iloc[4], pd.Timestamp("2030-01-01")]
    assert calc.incomplete_months(df, months) == ["2000-05", "2030-01"]
    out = calc.add_month(
        df,
        "2000-03-15",
        {"Sentiment": 1.0, "Expectations": 2.0, "Current Conditions": 3.0},
    )
    assert len(out) == 5 and out.loc[2, COLS].tolist() == [1.0, 2.0, 3.0]
    out = calc.add_month(out, "1999-12-01", {"Sentiment": 4.0})
    assert out["Date"].iloc[0] == pd.Timestamp("1999-12-01") and len(out) == 6


# ---------- derived series ----------


def test_trailing_norm_is_expanding_until_ten_years():
    s = pd.Series(np.arange(1, 131, dtype=float))
    norm = calc.trailing_norm(s)
    assert norm.iloc[0] == 1.0 and norm.iloc[9] == 5.5  # average so far
    assert norm.iloc[-1] == s.tail(120).mean()  # then the last 120 months


def test_gap_is_expectations_minus_current():
    df = frame([80.0] * 3, expectations=[70.0, 71.5, 90.0], current=[80.0, 80.0, 85.0])
    gaps = calc.gap_history(df)
    assert gaps[cfg.GAP_COL].tolist() == [-10.0, -8.5, 5.0]
    assert gaps[f"{cfg.GAP_COL} {cfg.NORM_LABEL}"].iloc[-1] == round(
        (-10 - 8.5 + 5) / 3, 4
    )


def test_level_equal_to_norm_counts_as_above():
    assert calc.level_side(77.6, 77.6) == "above"
    assert calc.level_side(77.5, 77.6) == "below"


def test_summary_table_columns_and_status():
    table = calc.summary_table(frame([60.0, 70.0, 80.0]))
    assert table["Series"].tolist() == [*COLS, cfg.GAP_COL]
    head = table.iloc[0]
    assert head["Current"] == 80.0 and head[cfg.NORM_LABEL] == 70.0
    assert head[f"vs {cfg.NORM_LABEL}"] == 10.0
    assert head["Status"] == cfg.STATUS_LABELS["above"]
    assert head["MoM"] == 10.0 and pd.isna(head["YoY"])
    assert set(table["Status"]) <= set(cfg.STATUS_FILLS) | {
        cfg.STATUS_LABELS["missing"]
    }


# ---------- regime, direction, extreme ----------


@pytest.mark.parametrize(
    "tail, regime, direction",
    [
        ([80, 80, 80, 90, 90, 90], "Upbeat", "improving"),  # above norm, +10
        ([90, 90, 90, 80, 80, 80], "Cooling", "deteriorating"),  # above norm, -10
        ([60, 60, 60, 50, 50, 50], "Depressed", "deteriorating"),
        ([50, 50, 50, 60, 60, 60], "Rebounding", "improving"),
    ],
)
def test_regime_quadrants(tail, regime, direction):
    base = [75.0] * 24 if regime in ("Depressed", "Rebounding") else [60.0] * 24
    sig = calc.get_signal(frame(base + [float(v) for v in tail]))
    assert (sig["regime"], sig["direction"]) == (regime, direction)


@pytest.mark.parametrize(
    "step, direction", [(2.0, "flat"), (2.1, "improving"), (-2.1, "deteriorating")]
)
def test_direction_band_is_two_points(step, direction):
    sig = calc.get_signal(frame([70.0] * 9 + [70.0 + step] * 3))
    assert sig["direction"] == direction


def test_stable_momentum_keeps_the_prior_trend():
    # A decisive fall below the norm, then a small rise inside the band.
    values = [80.0] * 24 + [70.0] * 3 + [71.0] * 3
    hist = calc.regime_history(frame(values))
    last = hist.iloc[-1]
    assert bool(last["stable"]) and last["trend"] == "falling"
    assert last["regime"] == "Depressed"
    assert calc.get_signal(frame(values))["market_read"].startswith("Momentum stable")


@pytest.mark.parametrize(
    "z, extreme",
    [(2.0, True), (-2.0, True), (1.996, True), (1.99, False), (-1.994, False)],
)
def test_extreme_flag_on_the_zscore_shown(monkeypatch, z, extreme):
    monkeypatch.setattr(calc, "zscore_last", lambda series, min_periods: z)
    sig = calc.get_signal(synthetic())
    assert sig["extreme"] is extreme
    assert sig["zscore"] == round(z, 2)


def test_short_history_has_no_zscores():
    sig = calc.get_signal(synthetic(60))
    assert sig["zscore"] is None and sig["gap_zscore"] is None
    assert sig["extreme"] is False
    assert validate_signal(sig, cfg.DIRECTION_LABELS, cfg.REGIME_LABELS) == []


# ---------- gap note ----------


@pytest.mark.parametrize(
    "gap, gap_z, key",
    [
        (-5.0, 1.5, "high"),
        (-5.0, -1.5, "low"),
        (2.0, 0.3, "positive"),
        (2.0, None, "positive"),
        (-5.0, 1.49, None),
        (0.0, None, None),
    ],
)
def test_gap_note(gap, gap_z, key):
    note = calc.gap_note(gap, -12.0, gap_z)
    if key is None:
        assert note is None
    else:
        assert note == cfg.GAP_NOTES[key].format(gap=gap, norm=-12.0)


def test_market_read_appends_gap_note():
    df = synthetic()
    df["Expectations"] = df["Current Conditions"] + 1.0  # gap above zero
    sig = calc.get_signal(df)
    assert sig["gap"] == 1.0
    assert sig["market_read"].endswith("which is rare.")


# ---------- data gaps and schema ----------


def test_signal_walks_back_past_an_incomplete_month():
    df = synthetic()
    full = calc.get_signal(df)
    extra = pd.DataFrame(
        [{"Date": df["Date"].iloc[-1] + pd.DateOffset(months=1), "Sentiment": 99.0}]
    )
    sig = calc.get_signal(pd.concat([df, extra], ignore_index=True))
    assert sig == full
    assert sig["as_of"] == f"{df['Date'].iloc[-1]:%Y-%m-%d}"


def test_signal_raises_when_no_month_is_complete():
    df = synthetic(3)
    df["Expectations"] = None
    with pytest.raises(ValueError):
        calc.get_signal(df)


def test_signal_schema():
    sig = calc.get_signal(synthetic())
    assert validate_signal(sig, cfg.DIRECTION_LABELS, cfg.REGIME_LABELS) == []
    assert (sig["indicator"], sig["region"], sig["type"]) == (
        "UMich Consumer Sentiment",
        "US",
        "leading",
    )
    for key in ("expectations", "current_conditions", "gap"):
        assert isinstance(sig[key], float)
    assert sig["gap"] == round(sig["expectations"] - sig["current_conditions"], 4)
    assert isinstance(sig["zscore"], float) and isinstance(sig["gap_zscore"], float)


# ---------- scripts ----------


def _write_umich(folder, df):
    month = df["Date"].dt.strftime("%B")
    year = df["Date"].dt.year
    pd.DataFrame({"Month": month, "YYYY": year, "ICS_ALL": df["Sentiment"]}).to_csv(
        os.path.join(folder, "tbmics.csv"), index=False
    )
    pd.DataFrame(
        {
            "Month": month,
            "YYYY": year,
            "ICC": df["Current Conditions"],
            "ICE": df["Expectations"],
        }
    ).to_csv(os.path.join(folder, "tbmiccice.csv"), index=False)


def test_extract_from_umich_imports_months_and_revisions(tmp_path):
    script = _load_script("extract_umcsi")
    stored = synthetic(24)
    out = tmp_path / "umcsi_history.csv"
    stored.iloc[:-2].assign(
        Sentiment=lambda d: d["Sentiment"].where(d.index != 3)
    ).to_csv(out, index=False)
    _write_umich(tmp_path, stored)
    new = [f"{d:%Y-%m}" for d in stored["Date"].iloc[-2:]]
    script.main(
        [
            "--from-umich",
            "--umich-dir",
            str(tmp_path),
            "--months",
            ",".join(new),
            "--out",
            str(out),
            "--report",
            str(tmp_path),
        ]
    )
    merged = calc.load_history(str(out))
    pd.testing.assert_frame_equal(merged, stored, check_dtype=False)
    report = pd.read_csv(tmp_path / "umcsi_import.csv")
    assert sorted(report["kind"]) == ["imported", "imported", "revised"]


def test_extract_refuses_an_incomplete_month(tmp_path):
    script = _load_script("extract_umcsi")
    df = synthetic(6)
    df.loc[5, "Current Conditions"] = None
    _write_umich(tmp_path, df)
    df.iloc[:5].to_csv(tmp_path / "h.csv", index=False)
    with pytest.raises(SystemExit, match="missing a series"):
        script.main(
            [
                "--from-umich",
                "--umich-dir",
                str(tmp_path),
                "--months",
                f"{df['Date'].iloc[5]:%Y-%m}",
                "--out",
                str(tmp_path / "h.csv"),
            ]
        )


def test_update_script_requires_final_and_saves(tmp_path):
    script = _load_script("update_umcsi")
    out = tmp_path / "h.csv"
    synthetic(12).to_csv(out, index=False)
    args = [
        "--month",
        "2001-01",
        "--sentiment",
        "50",
        "--expectations",
        "45",
        "--current",
        "55",
        "--out",
        str(out),
    ]
    with pytest.raises(SystemExit, match="final"):
        script.main(args)
    assert len(calc.load_history(str(out))) == 12
    script.main([*args, "--final"])
    saved = calc.load_history(str(out))
    assert len(saved) == 13 and saved.iloc[-1][COLS].tolist() == [50.0, 45.0, 55.0]
    with pytest.raises(SystemExit, match="outside"):
        script.main(
            [
                "--month",
                "2001-02",
                "--sentiment",
                "500",
                "--expectations",
                "1",
                "--current",
                "1",
                "--final",
                "--out",
                str(out),
            ]
        )


def test_validate_compare_cells_statuses():
    script = _load_script("validate_umcsi")
    stored = frame([1.0, 2.0, 3.0])
    ref = frame([1.0, 2.5, 3.0]).iloc[:2]
    cells = script.compare_cells(stored, ref, ["Sentiment"])
    assert cells["status"].tolist() == ["match", "mismatch", "stored only"]


# ---------- committed data ----------


def test_only_the_history_csv_is_tracked():
    try:
        tracked = subprocess.run(
            ["git", "ls-files"],
            cwd=paths.ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git not available")
    data_files = [f for f in tracked if f.startswith("data/")]
    umcsi = [
        f
        for f in data_files
        if "umcsi" in f.lower() or os.path.basename(f) in cfg.UMICH_FILES
    ]
    assert umcsi == [f"data/{cfg.DATA_FOLDER}/{cfg.HISTORY_FILE}"], umcsi
    assert not any(f.startswith("data/local/") for f in tracked)
    assert not any(f.lower().endswith((".xlsx", ".xlsm")) for f in tracked)
    assert cfg.LICENCE == "P"


def test_history_lives_in_data_umcsi():
    assert calc.history_path() == paths.dataset_path("umcsi", "umcsi_history.csv")
    assert os.path.exists(calc.history_path())


# ---------- real data (committed CSV) ----------


@pytest.fixture(scope="module")
def real() -> pd.DataFrame:
    return calc.load_history()


@pytest.fixture(scope="module")
def umich() -> pd.DataFrame:
    files = [paths.local_path(n) for n in cfg.UMICH_FILES]
    if not all(os.path.exists(f) for f in files):
        pytest.skip("UMich tables not in data/local/")
    return calc.parse_umich(
        {n: pd.read_csv(paths.local_path(n)) for n in cfg.UMICH_FILES}
    )


def _row(df: pd.DataFrame, month: str) -> list[float]:
    return df.loc[df["Date"] == pd.Timestamp(month), COLS].iloc[0].tolist()


def test_real_first_row_known_values(real):
    """Jan 1978, from UMich's published tables (tbmics.csv, tbmiccice.csv)."""
    assert real["Date"].iloc[0] == pd.Timestamp("1978-01-01")
    assert real[COLS].iloc[0].tolist() == [83.7, 75.7, 96.2]


def test_real_last_published_row_known_values(real):
    """Dec 2026, the last final month when the history was published."""
    assert real["Date"].max() >= pd.Timestamp("2026-12-01")
    assert _row(real, "2026-12-01") == [56.4, 58.7, 52.9]


def test_real_month_count(real):
    """588 months from Jan 1978 to Dec 2026, one row each."""
    assert (real["Date"] <= pd.Timestamp("2026-12-01")).sum() == 588


def test_real_history_matches_umich_finals(real, umich):
    """Known values: every stored month and series equals UMich's published final."""
    merged = real.merge(umich, on="Date", how="left", suffixes=("", "_umich"))
    for col in COLS:
        assert (merged[col] - merged[f"{col}_umich"]).abs().max() < 0.05, col
    assert real["Date"].is_unique and real["Date"].dt.is_month_start.all()
    assert real["Date"].min() == pd.Timestamp(cfg.START)


def test_real_history_has_no_gaps(real):
    months = pd.date_range(real["Date"].min(), real["Date"].max(), freq="MS")
    assert len(months) == len(real)
    assert real[COLS].notna().all(axis=None)


def test_real_preliminary_cells_differ_from_workbook(real):
    path = paths.local_path(cfg.SOURCE_WORKBOOK)
    if not os.path.exists(path):
        pytest.skip("workbook not in data/local/")
    raw = pd.read_excel(path, sheet_name=cfg.WORKBOOK_SHEET, engine="openpyxl")
    typed = calc.parse_workbook(raw, blank_preliminary=False).set_index("Date")
    stored = real.set_index("Date")
    for col, month in cfg.PRELIMINARY_CELLS:
        assert stored.loc[month, col] != typed.loc[month, col], (col, month)


def test_real_signal_is_valid(real):
    sig = calc.get_signal(real)
    assert validate_signal(sig, cfg.DIRECTION_LABELS, cfg.REGIME_LABELS) == []
    assert sig["zscore"] is not None and sig["gap_zscore"] is not None


def test_source_line_in_docs():
    line = f"Source: {cfg.SOURCE}"
    assert line == "Source: University of Michigan, Surveys of Consumers."
    for doc in ("README.md", os.path.join("data", "README.md")):
        with open(os.path.join(paths.ROOT, doc), encoding="utf-8") as f:
            assert line in f.read(), doc
