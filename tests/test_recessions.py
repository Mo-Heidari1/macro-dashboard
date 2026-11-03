"""Recession shading: USREC periods, the committed CSV, and the opt-in chart option."""

import importlib.util
import os

import pandas as pd
import pytest

from src.core import charts, paths, recessions


def _usrec(flags, start="2000-01-01"):
    dates = pd.date_range(start, periods=len(flags), freq="MS")
    return pd.DataFrame({"Date": dates, "USREC": flags})


def test_periods_cover_whole_months():
    periods = recessions.recession_periods(_usrec([0, 1, 1, 0, 0, 1, 0]))
    assert periods == [
        (pd.Timestamp("2000-02-01"), pd.Timestamp("2000-04-01")),
        (pd.Timestamp("2000-06-01"), pd.Timestamp("2000-07-01")),
    ]


def test_open_run_ends_one_month_after_last_row():
    periods = recessions.recession_periods(_usrec([0, 1, 1]))
    assert periods == [(pd.Timestamp("2000-02-01"), pd.Timestamp("2000-04-01"))]


def test_missing_values_count_as_no_recession():
    assert recessions.recession_periods(_usrec([0, None, 0])) == []


def test_mid_month_dates_snap_to_month_start():
    df = pd.DataFrame(
        {"Date": pd.to_datetime(["2000-01-15", "2000-02-15"]), "USREC": [1, 0]}
    )
    assert recessions.recession_periods(df) == [
        (pd.Timestamp("2000-01-01"), pd.Timestamp("2000-02-01"))
    ]


def test_committed_usrec_matches_nber_dates():
    """Known NBER cycles: Dec 2007 peak / Jun 2009 trough, Feb 2020 peak / Apr 2020 trough."""
    df = recessions.load_recessions().set_index("Date")["USREC"]
    assert df["2008-01-01":"2009-06-01"].eq(1).all()
    assert df["2007-12-01"] == 0 and df["2009-07-01"] == 0
    assert df["2020-03-01":"2020-04-01"].eq(1).all()
    assert df["2020-02-01"] == 0 and df["2020-05-01"] == 0
    periods = recessions.recession_periods(recessions.load_recessions())
    assert (pd.Timestamp("2008-01-01"), pd.Timestamp("2009-07-01")) in periods


def test_committed_usrec_is_monthly_and_binary():
    df = recessions.load_recessions()
    assert set(df["USREC"].unique()) <= {0, 1}
    assert df["Date"].is_unique and df["Date"].dt.is_month_start.all()
    assert os.path.dirname(paths.dataset_path("recessions", "usrec.csv")).endswith(
        "recessions"
    )


def test_shading_is_off_by_default():
    x = pd.date_range("2000-01-01", periods=6, freq="MS")
    assert (
        charts.line_chart(
            x, list(range(6)), "s", height=300, yaxis_title="y"
        ).layout.shapes
        == ()
    )
    fig = charts.multi_line_chart(
        [{"x": x, "y": list(range(6)), "name": "s"}], height=300, yaxis_title="y"
    )
    assert fig.layout.shapes == ()


def test_shading_is_clipped_to_the_data():
    x = pd.date_range("2000-01-01", periods=6, freq="MS")
    periods = [
        (
            pd.Timestamp("1999-06-01"),
            pd.Timestamp("2000-03-01"),
        ),  # starts before the data
        (pd.Timestamp("2000-05-01"), pd.Timestamp("2001-01-01")),  # ends after it
        (pd.Timestamp("1990-01-01"), pd.Timestamp("1991-01-01")),  # outside: dropped
    ]
    fig = charts.line_chart(
        x, list(range(6)), "s", height=300, yaxis_title="y", shade_periods=periods
    )
    spans = [(pd.Timestamp(s.x0), pd.Timestamp(s.x1)) for s in fig.layout.shapes]
    assert spans == [
        (pd.Timestamp("2000-01-01"), pd.Timestamp("2000-03-01")),
        (pd.Timestamp("2000-05-01"), pd.Timestamp("2000-06-01")),
    ]
    assert all(s.layer == "below" for s in fig.layout.shapes)


def _load_update_script():
    path = os.path.join(paths.ROOT, "scripts", "update_recessions.py")
    spec = importlib.util.spec_from_file_location("update_recessions", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_update_script_reports_changed_months():
    script = _load_update_script()
    old = _usrec([0, 1, 0])
    new = _usrec([0, 1, 1, 0])
    changes = script.changed_months(old, new)
    assert list(changes["Date"].dt.strftime("%Y-%m")) == ["2000-03", "2000-04"]


def test_update_script_rejects_a_key_argument():
    with pytest.raises(SystemExit):
        _load_update_script().main(["abc123"])
