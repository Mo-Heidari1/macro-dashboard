"""Tests for src/core: paths, transforms, signals, charts."""

import math
import os

import numpy as np
import pandas as pd
import pytest

from src.core import charts, paths
from src.core.loaders import parse_treasury_curve
from src.core.signals import (
    DEFAULT_DIRECTION_LABELS,
    direction_label,
    format_zscore,
    validate_signal,
)
from src.core.transforms import (
    change_over,
    last_complete_row,
    momentum_trend,
    rolling_mean_change,
    row_on_or_before,
    zscore_last,
)

# ---------- paths ----------


def test_paths_are_built_from_repo_root():
    assert paths.DATA_LOCAL == os.path.join(paths.ROOT, "data", "local")
    assert paths.DATA_ISM == os.path.join(paths.ROOT, "data", "ism")
    assert paths.DATA_YIELDS == os.path.join(paths.ROOT, "data", "yields")
    assert paths.dataset_path("ism", "x.csv") == os.path.join(paths.DATA_ISM, "x.csv")
    assert paths.local_path("x.csv") == os.path.join(paths.DATA_LOCAL, "x.csv")


def test_data_folders_hold_their_datasets():
    assert os.path.exists(paths.dataset_path("ism", "ism_history.csv"))
    assert os.path.exists(paths.dataset_path("ism", "ism_sectors.csv"))
    assert os.path.exists(paths.dataset_path("yields", "yields_history.csv"))
    assert not os.path.exists(os.path.join(paths.DATA_DIR, "sample"))


def test_resolve_prefers_local_override_then_committed(tmp_path):
    local, committed = tmp_path / "local", tmp_path / "yields"
    local.mkdir()
    committed.mkdir()
    (committed / "a.csv").write_text("Date\n")
    assert paths.resolve_data_file("a.csv", str(committed), str(local)) == (
        str(committed / "a.csv"),
        True,
    )
    (local / "a.csv").write_text("Date\n")
    assert paths.resolve_data_file("a.csv", str(committed), str(local)) == (
        str(local / "a.csv"),
        False,
    )


def test_resolve_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        paths.resolve_data_file("nope.csv", str(tmp_path), str(tmp_path))


# ---------- transforms ----------


def test_change_over_calendar_window():
    weekly = pd.DataFrame(
        {
            "Date": pd.date_range("2026-01-04", periods=5, freq="W-SUN"),
            "x": [1.0, 2.0, 4.5, np.nan, 7.123456],
        }
    )
    assert change_over(weekly, "x", pd.Timedelta(days=14)) == round(7.123456 - 4.5, 4)
    # prior week missing: nothing within one further window, so no change
    assert change_over(weekly, "x", pd.Timedelta(days=7)) is None
    assert change_over(weekly, "x", pd.Timedelta(days=60)) is None  # nothing old enough


def test_change_over_mixed_cadence():
    # weekly rows, then daily rows: a 7-day window is still one week
    dates = pd.to_datetime(
        [
            "2025-12-21",
            "2025-12-28",
            "2026-01-02",
            "2026-01-05",
            "2026-01-06",
            "2026-01-07",
            "2026-01-08",
            "2026-01-09",
        ]
    )
    df = pd.DataFrame({"Date": dates, "x": [1, 2, 3, 4, 5, 6, 7, 8.0]})
    assert change_over(df, "x", pd.Timedelta(days=7)) == 8.0 - 3.0  # vs 2026-01-02
    df.loc[7, "x"] = np.nan
    # latest row missing: walk back to 2026-01-08 (7) and compare with 2025-12-28 (2)
    assert change_over(df, "x", pd.Timedelta(days=7)) == 5.0


def test_change_over_months():
    df = pd.DataFrame(
        {
            "Date": pd.to_datetime(["2025-06-01", "2025-08-01", "2026-06-01"]),
            "x": [50.0, 51.0, 53.3],
        }
    )  # July 2025 missing
    assert change_over(df, "x", pd.DateOffset(months=12)) == pytest.approx(3.3)
    assert change_over(df, "x", pd.DateOffset(months=1)) is None  # May 2026 missing
    # stale comparison: the only older value is beyond one extra window
    assert change_over(df.iloc[[0, 2]], "x", pd.DateOffset(months=6)) is None


def test_last_complete_row_walks_back():
    df = pd.DataFrame({"a": [1, 2, 3, np.nan], "b": [1, 2, np.nan, 4]})
    assert last_complete_row(df, ["a", "b"]) == 1
    assert last_complete_row(df, ["b"]) == 3
    assert last_complete_row(df.iloc[2:], ["a", "b"]) is None


def test_row_on_or_before():
    df = pd.DataFrame(
        {
            "Date": pd.to_datetime(["2026-01-01", "2026-01-08", "2026-01-15"]),
            "v": [1, 2, 3],
        }
    )
    assert row_on_or_before(df, pd.Timestamp("2026-01-10"))["v"] == 2
    assert row_on_or_before(df, pd.Timestamp("2026-01-08"))["v"] == 2
    assert row_on_or_before(df, pd.Timestamp("2025-12-31")) is None


def test_zscore_last_known_value():
    # mean 3, sample std sqrt(2.5): (5 - 3) / 1.5811 = 1.2649
    assert zscore_last(pd.Series([1, 2, 3, 4, 5])) == pytest.approx(2 / math.sqrt(2.5))
    assert zscore_last(pd.Series([1, 2, 3]), min_periods=4) is None
    assert zscore_last(pd.Series([2.0, 2.0, 2.0])) is None  # zero variance


def test_rolling_mean_change():
    s = pd.Series([50, 51, 52, 54, 55, 56, 57.0])
    out = rolling_mean_change(s, 3)
    assert out.iloc[:5].isna().all()
    assert out.iloc[5] == pytest.approx(55 - 51)  # (54,55,56) vs (50,51,52)
    assert out.iloc[6] == pytest.approx(56 - 52.333333)


# ---------- signals ----------


def test_direction_label_band_is_exclusive():
    assert direction_label(1.0, 1.0) == "flat"
    assert direction_label(1.01, 1.0) == "improving"
    assert direction_label(-1.01, 1.0) == "deteriorating"
    assert direction_label(None, 1.0) == "flat"
    assert direction_label(0.1 + 0.2 - 0.2, 0.1) == "flat"  # float noise at the edge
    labels = {"up": "steepening", "down": "flattening", "flat": "flat"}
    assert direction_label(0.2, 0.1, labels) == "steepening"


def _valid_signal(**overrides) -> dict:
    sig = {
        "indicator": "Test",
        "region": "US",
        "type": "leading",
        "as_of": "2026-06-01",
        "level": 50.0,
        "change": 0.5,
        "zscore": None,
        "direction": "improving",
        "regime": "Expansion",
        "market_read": "One sentence.",
    }
    sig.update(overrides)
    return sig


def test_validate_signal_accepts_valid_and_optional_extreme():
    assert validate_signal(_valid_signal()) == []
    assert validate_signal(_valid_signal(extreme=True)) == []


@pytest.mark.parametrize(
    "override, fragment",
    [
        ({"region": "Mars"}, "region"),
        ({"type": "sideways"}, "type"),
        ({"direction": "steepening"}, "direction"),
        ({"as_of": "June 2026"}, "as_of"),
        ({"level": 50}, "level"),
        ({"extreme": "no"}, "extreme"),
        ({"bogus": 1}, "unexpected"),
    ],
)
def test_validate_signal_flags_problems(override, fragment):
    problems = validate_signal(_valid_signal(**override))
    assert any(fragment in p for p in problems)


def test_validate_signal_missing_key():
    sig = _valid_signal()
    del sig["market_read"]
    assert any("missing" in p for p in validate_signal(sig))


def test_validate_signal_custom_labels():
    labels = {"up": "steepening", "down": "flattening", "flat": "flat"}
    assert validate_signal(_valid_signal(direction="steepening"), labels) == []
    assert (
        validate_signal(_valid_signal(direction="improving"), DEFAULT_DIRECTION_LABELS)
        == []
    )


# ---------- charts ----------


def test_line_chart_with_reference_line():
    fig = charts.line_chart(
        [1, 2],
        [3, 4],
        "s",
        height=400,
        yaxis_title="Y",
        hline=50,
        hline_annotation="note",
    )
    assert fig.data[0].mode == "lines" and fig.data[0].name == "s"
    assert fig.layout.height == 400 and fig.layout.shapes[0].y0 == 50
    assert fig.layout.annotations[0].text == "note"
    assert fig.layout.title.text is None


def test_multi_line_chart_dash_and_mode():
    fig = charts.multi_line_chart(
        [
            {"x": [1], "y": [1], "name": "a", "mode": "lines+markers"},
            {"x": [1], "y": [2], "name": "b", "dash": "dot"},
        ],
        height=300,
        yaxis_title="Y",
        xaxis_type="log",
    )
    assert [t.mode for t in fig.data] == ["lines+markers", "lines"]
    assert fig.data[1].line.dash == "dot" and fig.layout.xaxis.type == "log"


# ---------- loaders ----------


def test_parse_treasury_curve_ignores_header_case():
    # Treasury's real-yield CSV uses "10 YR"; the nominal CSV uses "10 Yr".
    raw = pd.DataFrame(
        {"Date": ["10/20/2026"], "5 YR": [2.55], "10 YR": [2.77], "1.5 Month": [3.9]}
    )
    out = parse_treasury_curve(raw, {"5 Yr": "5yr TIPS", "10 Yr": "10yr TIPS"})
    assert list(out.columns) == ["Date", "5yr TIPS", "10yr TIPS"]
    assert out["Date"].iloc[0] == pd.Timestamp("2026-10-20")
    assert out["10yr TIPS"].iloc[0] == 2.77


def test_format_zscore():
    assert format_zscore(None) == "n/a: needs 10y history"
    assert format_zscore(0.04) == "+0.04"
    assert format_zscore(-1.234) == "-1.23"


def _luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("label", ["Growth", "Contraction", "Neutral"])
def test_status_cells_set_readable_text_colour(label):
    css = charts.status_cell_css(label)
    fill = charts.STATUS_CELL_FILLS[label]
    assert css == f"background-color: {fill}; color: {charts.STATUS_CELL_TEXT}"
    assert _contrast(fill, charts.STATUS_CELL_TEXT) >= 4.5  # WCAG AA, normal text


def test_other_cells_are_unstyled():
    assert charts.status_cell_css("N/A") == ""
    assert charts.status_cell_css(None) == ""


def test_validate_signal_accepts_optional_gap_keys():
    sig = _valid_signal(
        expectations=70.0, current_conditions=80.0, gap=-10.0, gap_zscore=None
    )
    assert validate_signal(sig) == []


@pytest.mark.parametrize(
    "key", ["expectations", "current_conditions", "gap", "gap_zscore"]
)
def test_validate_signal_flags_non_float_gap_keys(key):
    problems = validate_signal(_valid_signal(**{key: "high"}))
    assert any(key in p for p in problems)


def test_momentum_trend_hysteresis():
    """Outside the band the sign decides; inside it the prior trend carries."""
    momentum = pd.Series([None, 0.5, -0.5, 3.0, 1.0, -1.9, -2.5, 0.0, 2.0])
    out = momentum_trend(momentum, band=2.0)
    assert out["trend"].tolist() == [
        "rising",  # no momentum yet: counts as rising
        "rising",  # first stable month, no prior: sign of +0.5
        "rising",  # stable: carries the prior month's rising (not the sign)
        "rising",
        "rising",
        "rising",
        "falling",  # -2.5 leaves the band
        "falling",
        "falling",  # +2.0 is on the band edge: still stable
    ]
    assert out["stable"].tolist() == [
        True,
        True,
        True,
        False,
        True,
        True,
        False,
        True,
        True,
    ]


def test_dual_axis_chart_gives_each_series_its_own_colour():
    # the Home chart's two lines were both theme blues; they now take two
    # distinct colour-blind-safe colours, and the data passes through unchanged
    x = pd.date_range("2026-01-01", periods=3, freq="MS")
    fig = charts.dual_axis_chart(
        x,
        [50.0, 51.0, 52.0],
        "ISM PMI",
        "ISM PMI",
        [4.0, 4.1, 4.2],
        "10yr Yield %",
        "10yr Yield %",
        height=420,
        hline_left=50,
    )
    left, right = fig.data
    assert (left.line.color, right.line.color) == (
        charts.SERIES_COLORS["orange"],
        charts.SERIES_COLORS["sky_blue"],
    )
    assert left.line.color != right.line.color
    assert list(left.y) == [50.0, 51.0, 52.0] and list(right.y) == [4.0, 4.1, 4.2]
    assert (left.yaxis, right.yaxis) == ("y", "y2")
    assert fig.layout.showlegend is not False and fig.layout.legend.orientation == "h"


def test_multi_line_chart_draws_only_the_given_x_ticks_and_colours():
    # log axis with labelled ticks only (no automatic minor labels), and one
    # colour per series; the data passes through unchanged
    fig = charts.multi_line_chart(
        [
            {"x": [0.25, 1, 10], "y": [4.0, 4.1, 4.2], "name": "a", "color": "#E69F00"},
            {"x": [0.25, 1, 10], "y": [3.0, 3.1, 3.2], "name": "b", "color": "#56B4E9"},
        ],
        height=300,
        yaxis_title="Yield %",
        xaxis_type="log",
        xticks=([0.25, 1, 10], ["3mo", "1yr", "10yr"]),
    )
    axis = fig.layout.xaxis
    assert axis.type == "log" and axis.tickmode == "array"
    assert list(axis.tickvals) == [0.25, 1, 10]
    assert list(axis.ticktext) == ["3mo", "1yr", "10yr"]
    assert [t.line.color for t in fig.data] == ["#E69F00", "#56B4E9"]
    assert [t.marker.color for t in fig.data] == ["#E69F00", "#56B4E9"]
    assert list(fig.data[1].y) == [3.0, 3.1, 3.2]


def test_multi_line_chart_defaults_are_unchanged():
    # callers that pass no ticks or colours get the same figure as before
    fig = charts.multi_line_chart(
        [{"x": [1, 2], "y": [1.0, 2.0], "name": "a", "dash": "dot"}],
        height=300,
        yaxis_title="Index",
    )
    assert fig.layout.xaxis.tickmode is None and fig.layout.xaxis.ticktext is None
    assert fig.data[0].line.color is None and fig.data[0].line.dash == "dot"
    assert fig.data[0].marker.color is None and fig.data[0].hovertemplate is None
