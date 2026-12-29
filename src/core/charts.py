"""
Shared Plotly figure builders. Pages pass in data and labels; layout choices
live here so every page draws charts the same way.

These builders reproduce the pre-refactor figures (same traces, same
layout), except that dual_axis_chart sets its two series colours from
SERIES_COLORS so the lines can be told apart. Recession shading is opt-in
(`shade_periods`), so figures that don't ask for it are unchanged.
"""

import pandas as pd
import plotly.graph_objects as go

REFERENCE_LINE = {"line_dash": "dash", "line_color": "gray"}
# Series colours for charts that set them: the Okabe-Ito colour-blind-safe
# palette. Orange and sky blue stay distinct for red-green colour blindness and
# are bright enough to read on the dark Streamlit theme.
SERIES_COLORS = {
    "orange": "#E69F00",
    "sky_blue": "#56B4E9",
    "bluish_green": "#009E73",
    "vermillion": "#D55E00",
    "reddish_purple": "#CC79A7",
}
RECESSION_SHADE = {
    "fillcolor": "gray",
    "opacity": 0.2,
    "line_width": 0,
    "layer": "below",
}


def _layout(fig: go.Figure, **kwargs) -> go.Figure:
    """Apply layout settings, skipping any left as None."""
    fig.update_layout(**{k: v for k, v in kwargs.items() if v is not None})
    return fig


def add_shading(fig: go.Figure, periods, x_values) -> go.Figure:
    """
    Shade each (start, end) period as a grey band behind the traces, clipped
    to the span of `x_values` so the bands never widen the x-axis.
    """
    x = pd.to_datetime(pd.Series(list(x_values))).dropna()
    if x.empty:
        return fig
    lo, hi = x.min(), x.max()
    for start, end in periods:
        x0, x1 = max(pd.Timestamp(start), lo), min(pd.Timestamp(end), hi)
        if x0 < x1:
            fig.add_vrect(x0=x0, x1=x1, **RECESSION_SHADE)
    return fig


def line_chart(
    x,
    y,
    name: str,
    *,
    height: int,
    yaxis_title: str,
    hline: float | None = None,
    hline_annotation: str | None = None,
    title: str | None = None,
    margin_top: int = 20,
    shade_periods: list | None = None,
) -> go.Figure:
    """
    Single time-series line, with an optional dashed reference line and
    optional shaded (start, end) periods such as recessions.
    """
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=y, mode="lines", name=name))
    if hline is not None:
        extra = {"annotation_text": hline_annotation} if hline_annotation else {}
        fig.add_hline(y=hline, **REFERENCE_LINE, **extra)
    if shade_periods:
        add_shading(fig, shade_periods, x)
    return _layout(
        fig,
        height=height,
        yaxis_title=yaxis_title,
        title=title,
        margin={"t": margin_top},
    )


def multi_line_chart(
    traces: list[dict],
    *,
    height: int,
    yaxis_title: str,
    xaxis_title: str | None = None,
    xaxis_type: str | None = None,
    margin_top: int = 20,
    shade_periods: list | None = None,
    hline: float | None = None,
    xticks: tuple[list, list] | None = None,
) -> go.Figure:
    """
    Several lines on one axis. Each trace is a dict with x, y, name, and
    optionally mode (default "lines"), dash, color (line and markers), and
    text with a hovertemplate. Optional: shaded (start, end) periods on a
    date x-axis, a dashed reference line, and xticks = (values, labels):
    only those x ticks are drawn, with no automatic or minor labels.
    """
    fig = go.Figure()
    for t in traces:
        line = {k: t[k] for k in ("dash", "color") if t.get(k)}
        extra = {"line": line} if line else {}
        if t.get("color"):
            extra["marker"] = {"color": t["color"]}
        for key in ("text", "hovertemplate"):
            if t.get(key) is not None:
                extra[key] = t[key]
        fig.add_trace(
            go.Scatter(
                x=t["x"], y=t["y"], mode=t.get("mode", "lines"), name=t["name"], **extra
            )
        )
    if hline is not None:
        fig.add_hline(y=hline, **REFERENCE_LINE)
    if shade_periods:
        add_shading(fig, shade_periods, [v for t in traces for v in t["x"]])
    if xticks is not None:
        values, labels = xticks
        fig.update_xaxes(tickmode="array", tickvals=list(values), ticktext=list(labels))
    return _layout(
        fig,
        height=height,
        xaxis_title=xaxis_title,
        yaxis_title=yaxis_title,
        xaxis_type=xaxis_type,
        margin={"t": margin_top},
    )


def dual_axis_chart(
    x,
    y_left,
    name_left: str,
    title_left: str,
    y_right,
    name_right: str,
    title_right: str,
    *,
    height: int,
    hline_left: float | None = None,
    color_left: str = SERIES_COLORS["orange"],
    color_right: str = SERIES_COLORS["sky_blue"],
) -> go.Figure:
    """
    Two series on independent left/right y-axes, legend across the top. Each
    series gets its own colour (default orange left, sky blue right), so the
    lines stay apart instead of taking two blues from the theme palette.
    """
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x, y=y_left, name=name_left, yaxis="y1", line={"color": color_left}
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=y_right, name=name_right, yaxis="y2", line={"color": color_right}
        )
    )
    if hline_left is not None:
        fig.add_hline(y=hline_left, **REFERENCE_LINE, yref="y1")
    return _layout(
        fig,
        height=height,
        margin={"t": 20},
        yaxis={"title": title_left},
        yaxis2={"title": title_right, "overlaying": "y", "side": "right"},
        legend={"orientation": "h", "y": 1.1},
    )


def heatmap_chart(
    z,
    x,
    y,
    *,
    zmid: float,
    colorbar_title: str,
    hovertemplate: str,
    height: int,
) -> go.Figure:
    """Diverging red-to-green heatmap centred on `zmid`."""
    fig = go.Figure(
        data=go.Heatmap(
            z=z,
            x=x,
            y=y,
            colorscale="RdYlGn",
            zmid=zmid,
            colorbar={"title": colorbar_title},
            hovertemplate=hovertemplate,
        )
    )
    return _layout(fig, height=height, margin={"t": 20})


def bar_chart(x, y, *, height: int, yaxis_title: str) -> go.Figure:
    """Simple vertical bar chart."""
    fig = go.Figure()
    fig.add_trace(go.Bar(x=x, y=y))
    return _layout(fig, height=height, yaxis_title=yaxis_title, margin={"t": 20})


# Table cells labelled Growth / Contraction / Neutral: pale fills always paired
# with dark text, so the label stays readable on both light and dark themes
# (Streamlit's dark theme otherwise draws near-white text on the pale fill).
STATUS_CELL_FILLS = {
    "Growth": "#c6efce",
    "Contraction": "#ffc7ce",
    "Neutral": "#fff2cc",
}
STATUS_CELL_TEXT = "#1a1a1a"


def status_cell_css(value, fills: dict | None = None) -> str:
    """
    Pandas Styler CSS for a status label cell; empty for any other value.
    `fills` maps a module's own labels to colours (default STATUS_CELL_FILLS).
    """
    fill = (STATUS_CELL_FILLS if fills is None else fills).get(value)
    return f"background-color: {fill}; color: {STATUS_CELL_TEXT}" if fill else ""
