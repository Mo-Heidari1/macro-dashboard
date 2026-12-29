"""
COT Positioning — managed-money net positions in energy and metals futures
(CFTC Commitments of Traders): an all-market summary, then one market's
net % of open interest against its trailing 3-year 10th / 90th percentiles,
and its longs and shorts.

Data: CFTC Disaggregated Futures-and-Options Combined reports (public
domain; committed in data/cot/); the source line (config SOURCE) is shown
on the page. No recession shading: positioning is a market measure, not a
macro cycle series.
"""

import pandas as pd
import streamlit as st

from src.core import charts
from src.core.signals import format_zscore
from src.modules.cot import calculations as calc
from src.modules.cot import config as cfg

st.set_page_config(page_title=cfg.BROWSER_TITLE, layout="wide")
st.title(cfg.PAGE_TITLE)
st.markdown(f"**Why it matters.** {cfg.WHY_IT_MATTERS}")

df = calc.load_history()
summary = calc.summary_table(df)
latest = pd.Timestamp(summary["As of"].max())
st.caption(
    f"As of {latest:%Y-%m-%d} (latest CFTC report; positions as of that date) · "
    "weekly reports since 2006, twice weekly since December 2026; signals use the "
    "latest report in each week"
)
st.caption(f"Source: {cfg.SOURCE}")
st.caption(f"Contracts: {cfg.CONTRACT_NOTES}")

# ---------- all markets ----------
st.subheader("Positioning across markets")
st.caption(
    f"Net % OI = managed-money longs minus shorts, as % of open interest. Crowded at "
    f"or beyond the {cfg.CROWDED_LONG_PCTILE:.0f}th / {cfg.CROWDED_SHORT_PCTILE:.0f}th "
    f"percentile of the trailing {cfg.WINDOW_WEEKS} weeks (3 years; at least "
    f"{cfg.MIN_WEEKS} weeks of data). A market where managed money averages under "
    f"{cfg.THIN_GROSS_PCT:.0f}% of open interest (longs + shorts) is marked thin and "
    "gets no crowded label."
)
crowded = {cfg.REGIMES["long"], cfg.REGIMES["short"]}
fills = {label: charts.STATUS_CELL_FILLS["Neutral"] for label in crowded}
st.dataframe(
    summary.style.format(
        {
            "Net % OI": "{:+.1f}%",
            "4w change (pp)": "{:+.1f}",
            "3y percentile": "{:.0f}",
            "Z-score (3y)": "{:+.2f}",
            "MM gross % OI (3y avg)": "{:.1f}%",
        },
        na_rep="—",
    ).map(lambda v: charts.status_cell_css(v, fills), subset=["Position"]),
    use_container_width=True,
    hide_index=True,
    height=35 * (len(summary) + 1) + 3,  # every market, no inner scroll
)
with st.expander(f"Net % OI, last {cfg.SUMMARY_RECENT_WEEKS} weeks"):
    recent = calc.recent_table(df)
    st.dataframe(
        recent.style.format(
            {c: "{:+.1f}" for c in recent.columns if c != "Market"}, na_rep="—"
        ),
        use_container_width=True,
        hide_index=True,
    )

# ---------- one market ----------
st.divider()
group = st.radio("Group", cfg.GROUPS, horizontal=True)
markets = [m for m, spec in cfg.MARKETS.items() if spec["group"] == group]
market = st.selectbox("Market", markets)
spec = cfg.MARKETS[market]
sig = calc.get_signal(df, market)
hist = calc.signal_history(df, market)
row = hist[hist[cfg.NET_COL].notna()].iloc[-1]
# weeks with no report have no date: plot them at the week's end, as gaps
x = hist["Date"].fillna(hist["Week"].dt.end_time.dt.normalize())

st.subheader(f"{market}: managed money")
st.caption(
    f"{spec['contract']} · CFTC code {spec['code']} · as of {sig['as_of']} · "
    f"history from {hist['Date'].min():%Y-%m-%d}"
)
k1, k2, k3, k4, k5 = st.columns([1.1, 1.6, 0.9, 0.9, 1.1])  # room for the label
k1.metric(
    "Net % of open interest",
    f"{sig['level']:+.1f}%",
    None if sig["change"] is None else f"{sig['change']:+.1f} pp over 4 weeks",
    delta_color="off",  # more or less net length is neither good nor bad
)
k2.metric("Position (3y)", sig["regime"])
k3.metric("Percentile vs 3y", "—" if pd.isna(row["Pctile"]) else f"{row['Pctile']:.0f}")
k4.metric("Z-score vs 3y", format_zscore(sig["zscore"]))
k5.metric("MM gross % OI (3y avg)", f"{row['GrossAvg']:.1f}%")
st.caption(f"{sig['market_read']} 4-week direction: {sig['direction']}.")

fig = charts.multi_line_chart(
    [
        {"x": x, "y": hist[cfg.NET_COL].round(2), "name": "Net % OI"},
        {
            "x": x,
            "y": hist["P90"].round(2),
            "name": "Trailing 3y 90th percentile",
            "dash": "dot",
        },
        {
            "x": x,
            "y": hist["P10"].round(2),
            "name": "Trailing 3y 10th percentile",
            "dash": "dot",
        },
    ],
    height=420,
    yaxis_title="Net position, % of open interest",
    hline=0.0,
)
st.plotly_chart(fig, use_container_width=True)

pos = calc.positions_history(df, market)
st.subheader("Longs and shorts")
fig = charts.multi_line_chart(
    [
        {"x": pos["Date"], "y": pos["Longs % OI"].round(2), "name": "Longs % OI"},
        {"x": pos["Date"], "y": pos["Shorts % OI"].round(2), "name": "Shorts % OI"},
    ],
    height=320,
    yaxis_title="% of open interest",
)
st.plotly_chart(fig, use_container_width=True)
