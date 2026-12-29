"""Smoke tests: every page renders without an exception from the committed data."""

import os

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.core import paths
from src.core.signals import ZSCORE_NA_LABEL
from src.modules.ism_manufacturing import config as ism_cfg
from src.modules.ism_services import config as services_cfg

PAGES = [
    "Home.py",
    "pages/1_Treasury_Yields.py",
    "pages/2_ISM_Manufacturing.py",
    "pages/3_ISM_Services.py",
    "pages/5_COT_Positioning.py",
]
ISM_PAGES = ["pages/2_ISM_Manufacturing.py", "pages/3_ISM_Services.py"]


def _run(page: str) -> AppTest:
    at = AppTest.from_file(os.path.join(paths.ROOT, page), default_timeout=120)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _text(at: AppTest) -> str:
    parts = [c.value for c in at.caption] + [i.value for i in at.info]
    parts += [m.value for m in at.markdown]
    return " ".join(parts)


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page):
    _run(page)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_shows_as_of_and_source(page):
    captions = " ".join(c.value for c in _run(page).caption)
    assert "As of" in captions
    assert "Source" in captions


@pytest.mark.parametrize("page", ["Home.py", *ISM_PAGES])
def test_no_sample_or_illustrative_labels(page):
    text = _text(_run(page))
    assert "Sample data" not in text
    assert "Illustrative" not in text and "illustrative" not in text


def test_ism_page_shows_attribution_and_zscore():
    at = _run("pages/2_ISM_Manufacturing.py")
    assert f"Source: {ism_cfg.SOURCE}" in [c.value for c in at.caption]
    z = next(m for m in at.metric if m.label == "Z-score vs 10y")
    assert z.value != ZSCORE_NA_LABEL
    float(z.value)


def _ism_page(monkeypatch, env=None, secret=None, page=ISM_PAGES[0]) -> AppTest:
    monkeypatch.delenv(ism_cfg.DATA_ENTRY_FLAG, raising=False)
    if env is not None:
        monkeypatch.setenv(ism_cfg.DATA_ENTRY_FLAG, env)
    at = AppTest.from_file(os.path.join(paths.ROOT, page), default_timeout=120)
    if secret is not None:
        at.secrets[ism_cfg.DATA_ENTRY_FLAG] = secret
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


@pytest.mark.parametrize("page", ISM_PAGES)
def test_data_entry_form_hidden_by_default(monkeypatch, page):
    at = _ism_page(monkeypatch, page=page)
    assert not at.get("form")
    assert "Add This Month's Data" not in [t.label for t in at.tabs]


@pytest.mark.parametrize("page", ISM_PAGES)
@pytest.mark.parametrize("env, secret", [("true", None), (None, True), ("1", None)])
def test_data_entry_form_shown_when_flag_set(monkeypatch, env, secret, page):
    at = _ism_page(monkeypatch, env=env, secret=secret, page=page)
    assert at.get("form")
    assert "Add This Month's Data" in [t.label for t in at.tabs]


@pytest.mark.parametrize("page", ISM_PAGES)
def test_data_entry_flag_false_keeps_form_hidden(monkeypatch, page):
    at = _ism_page(monkeypatch, env="false", secret=False, page=page)
    assert not at.get("form")


def test_ism_attribution_is_exact():
    expected = (
        "Source: ISM Manufacturing Report On Business (Institute for Supply "
        "Management). 1948\u2013Nov 2026: ISM monthly releases (ismworld.org), with "
        "historical data via Investing.com and Quandl."
    )
    at = _run("pages/2_ISM_Manufacturing.py")
    assert expected in [c.value for c in at.caption]
    for doc in ("README.md", "CLAUDE.md", os.path.join("data", "README.md")):
        with open(os.path.join(paths.ROOT, doc), encoding="utf-8") as f:
            text = f.read()
        assert expected in text, doc
        assert "compiled from public" not in text, doc


@pytest.mark.parametrize("page", PAGES)
def test_coloured_table_cells_set_their_own_text_colour(page):
    # A pale fill without an explicit text colour is unreadable in dark mode.
    import re

    at = _run(page)
    for frame in at.dataframe:
        for rule in re.findall(r"\{([^}]*)\}", frame.proto.styler.styles):
            if "background-color" in rule:
                assert re.search(r"(?<!background-)color\s*:", rule), rule


def test_services_page_attribution_and_signal_row():
    expected = (
        "Source: ISM Services Report On Business (Institute for Supply "
        "Management). Jul 1997–Nov 2026: ISM monthly releases (ismworld.org), "
        "with historical data via Investing.com and Quandl."
    )
    assert f"Source: {services_cfg.SOURCE}" == expected
    at = _run("pages/3_ISM_Services.py")
    assert [t.value for t in at.title] == ["ISM Services PMI"]
    assert expected in [c.value for c in at.caption]
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Services PMI"] == "55.8"
    assert metrics["Regime"] == "Expansion"
    assert metrics["Z-score vs 10y"] != ZSCORE_NA_LABEL
    assert "Factory" not in _text(at)  # Services wording, not Manufacturing's


def test_services_attribution_in_docs():
    expected = f"Source: {services_cfg.SOURCE}"
    for doc in ("README.md", "CLAUDE.md", os.path.join("data", "README.md")):
        with open(os.path.join(paths.ROOT, doc), encoding="utf-8") as f:
            assert expected in f.read(), doc


# ---------- UMich Consumer Sentiment ----------

UMCSI_PAGE = "pages/4_Consumer_Sentiment.py"


def _umcsi_page(monkeypatch, tmp_path, synthetic_data=True, env=None) -> AppTest:
    """
    Run the UMCSI page: on synthetic data in tmp_path (the default, so the
    form tests never touch the committed CSV), or on the committed history.
    """
    from test_umcsi import synthetic  # tests/ is on sys.path under pytest

    from src.modules.umcsi import calculations as umcsi_calc

    monkeypatch.delenv(ism_cfg.DATA_ENTRY_FLAG, raising=False)
    if env is not None:
        monkeypatch.setenv(ism_cfg.DATA_ENTRY_FLAG, env)
    if synthetic_data:
        path = tmp_path / "umcsi_history.csv"
        synthetic(150).to_csv(path, index=False)
        monkeypatch.setattr(umcsi_calc, "history_path", lambda: str(path))
    at = AppTest.from_file(os.path.join(paths.ROOT, UMCSI_PAGE), default_timeout=120)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def test_umcsi_page_runs_on_the_committed_data(monkeypatch, tmp_path):
    from src.modules.umcsi import calculations as umcsi_calc
    from src.modules.umcsi import config as umcsi_cfg

    at = _umcsi_page(monkeypatch, tmp_path, synthetic_data=False)
    latest = umcsi_calc.load_history()["Date"].max()
    captions = [c.value for c in at.caption]
    assert any(c.startswith(f"As of {latest:%B %Y}") for c in captions)
    assert not at.info  # no licence-pending note
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Regime"] in umcsi_cfg.REGIME_LABELS
    assert len(at.get("plotly_chart")) == 3 and at.dataframe


def test_umcsi_page_shows_source_line_as_of_and_signal(monkeypatch, tmp_path):
    from src.modules.umcsi import config as umcsi_cfg

    source = "Source: University of Michigan, Surveys of Consumers."
    at = _umcsi_page(monkeypatch, tmp_path)
    captions = [c.value for c in at.caption]
    assert f"Source: {umcsi_cfg.SOURCE}" == source
    assert captions.count(source) == 1
    assert any(c.startswith("As of ") for c in captions)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Regime"] in umcsi_cfg.REGIME_LABELS
    assert metrics["Z-score vs 10y"] != ZSCORE_NA_LABEL
    assert {"Expectations", "Current Conditions", "Gap z-score vs 10y"} <= set(metrics)
    assert not at.info


def test_umcsi_charts_have_recession_shading(monkeypatch, tmp_path):
    import json

    at = _umcsi_page(monkeypatch, tmp_path)
    charts_ = [json.loads(c.proto.spec) for c in at.get("plotly_chart")]
    assert len(charts_) == 3
    for spec in charts_:
        assert any(s.get("layer") == "below" for s in spec["layout"].get("shapes", []))


def test_umcsi_status_cells_set_their_own_text_colour(monkeypatch, tmp_path):
    import re

    at = _umcsi_page(monkeypatch, tmp_path)
    styles = at.dataframe[0].proto.styler.styles
    rules = [r for r in re.findall(r"\{([^}]*)\}", styles) if "background-color" in r]
    assert rules
    for rule in rules:
        assert re.search(r"(?<!background-)color\s*:", rule), rule


def test_umcsi_data_entry_hidden_by_default(monkeypatch, tmp_path):
    at = _umcsi_page(monkeypatch, tmp_path)
    assert not at.get("form")
    assert "Add This Month's Data" not in [t.label for t in at.tabs]


def test_umcsi_data_entry_saves_final_readings_only(monkeypatch, tmp_path):
    at = _umcsi_page(monkeypatch, tmp_path, env="true")
    assert at.get("form")
    for box, value in zip(at.number_input, (50.0, 45.0, 55.0)):
        box.set_value(value)
    at.button[0].click().run()
    assert at.error and "final" in at.error[0].value
    saved = pd.read_csv(tmp_path / "umcsi_history.csv")
    assert len(saved) == 150

    at.checkbox[0].check()
    for box, value in zip(at.number_input, (50.0, 45.0, 55.0)):
        box.set_value(value)
    at.button[0].click().run()
    assert at.success
    saved = pd.read_csv(tmp_path / "umcsi_history.csv")
    assert len(saved) == 151
    assert saved.iloc[-1][
        ["Sentiment", "Expectations", "Current Conditions"]
    ].tolist() == [
        50.0,
        45.0,
        55.0,
    ]


def test_home_subtitle_names_what_the_dashboard_covers():
    subtitle = _run("Home.py").caption[0].value
    for name in (
        "Treasury",
        "ISM Manufacturing",
        "Services",
        "University of Michigan",
        "Commitments of Traders",
    ):
        assert name in subtitle
    assert "to come" not in subtitle  # no promise of future modules
    assert "rather than a macro regime" in subtitle  # positioning is no regime


def test_home_points_to_the_sidebar_without_naming_pages():
    # a generic pointer, so it stays right as pages are added
    text = _text(_run("Home.py"))
    assert "Use the sidebar to open any indicator page." in text
    assert "Treasury Yields or ISM Manufacturing" not in text


def test_yield_curve_chart_labels_maturities_and_colours_each_date():
    import json

    from src.core import charts
    from src.modules.treasury_yields import config as yields_cfg

    at = _run("pages/1_Treasury_Yields.py")
    specs = [json.loads(c.proto.spec) for c in at.get("plotly_chart")]
    curve = next(s for s in specs if s["layout"].get("xaxis", {}).get("type") == "log")
    axis = curve["layout"]["xaxis"]
    assert axis["title"]["text"] == "Maturity"
    assert axis["tickmode"] == "array"
    assert axis["ticktext"] == yields_cfg.NOMINAL_TENORS  # every tenor is in the data
    assert axis["tickvals"] == pytest.approx(
        [yields_cfg.MATURITY_YEARS[t] for t in yields_cfg.NOMINAL_TENORS]
    )
    colours = [t["line"]["color"] for t in curve["data"]]
    assert len(colours) == 3 and len(set(colours)) == 3
    assert set(colours) <= set(charts.SERIES_COLORS.values())
    for trace in curve["data"]:
        assert trace["hovertemplate"] == "%{text}: %{y:.2f}%"
        assert set(trace["text"]) <= set(yields_cfg.NOMINAL_TENORS)
