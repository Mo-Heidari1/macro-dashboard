"""
UMich Consumer Sentiment — headline vs its 10-year average with recession
shading, Expectations vs Current Conditions and their gap, a summary
table, and a monthly data-entry form (shown only when ENABLE_DATA_ENTRY is
set).

Data: University of Michigan Surveys of Consumers. Licence R: the data is
read only from data/local/ (git-ignored); without it (as on the public
app) the page shows a licence-pending note and no values. The required
UMich attribution is shown wherever the data is.
"""

import pandas as pd
import streamlit as st

from src.core import charts, recessions
from src.core.credentials import flag_enabled
from src.core.signals import format_zscore
from src.modules.umcsi import calculations as calc
from src.modules.umcsi import config as cfg

st.set_page_config(page_title=cfg.BROWSER_TITLE, layout="wide")
st.title(cfg.PAGE_TITLE)
st.markdown(f"**Why it matters.** {cfg.WHY_IT_MATTERS}")

if not calc.has_local_data():
    st.info(cfg.LICENCE_PENDING_NOTE)
    st.stop()

df = calc.load_history()
sig = calc.get_signal(df)
as_of = pd.Timestamp(sig["as_of"])
st.caption(
    f"As of {as_of:%B %Y} (latest month with all {len(cfg.SERIES_COLS)} series) · "
    f"monthly · {len(df):,} months since {df['Date'].min():%Y}"
)
st.caption(f"Source: {cfg.SOURCE}")

# ---------- signal row ----------
k1, k2, k3, k4 = st.columns(4)
k1.metric(
    "Sentiment index",
    f"{sig['level']:.1f}",
    None if sig["change"] is None else f"{sig['change']:+.1f} MoM",
)
k2.metric("Regime", sig["regime"])
k3.metric("Momentum (3m vs prior 3m)", sig["direction"])
k4.metric("Z-score vs 10y", format_zscore(sig["zscore"]))
extreme = f" Extreme reading (|z| at or above {cfg.EXTREME_ZSCORE:g})."
st.caption(sig["market_read"] + (extreme if sig["extreme"] else ""))

g1, g2, g3, g4 = st.columns(4)
g1.metric("Expectations", f"{sig['expectations']:.1f}")
g2.metric("Current Conditions", f"{sig['current_conditions']:.1f}")
g3.metric("Gap (Expectations − Current)", f"{sig['gap']:+.1f}")
g4.metric("Gap z-score vs 10y", format_zscore(sig["gap_zscore"]))

periods = recessions.recession_periods(recessions.load_recessions())

# Manual entry writes the local data file, so it is off unless the
# ENABLE_DATA_ENTRY flag is set (st.secrets or environment).
data_entry = flag_enabled(cfg.DATA_ENTRY_FLAG, st.secrets)
tab_names = ["Overview", "Expectations vs Current Conditions"]
if data_entry:
    tab_names.append("Add This Month's Data")
tab_overview, tab_gap, *tab_update = st.tabs(tab_names)

# ---------- Overview tab ----------
with tab_overview:
    st.subheader("Latest readings vs their 10-year average")
    table = calc.summary_table(df)
    vs_norm = f"vs {cfg.NORM_LABEL}"
    fills = {
        label: charts.STATUS_CELL_FILLS[key] for label, key in cfg.STATUS_FILLS.items()
    }
    st.dataframe(
        table.style.format(
            {
                "Current": "{:.1f}",
                cfg.NORM_LABEL: "{:.1f}",
                vs_norm: "{:+.1f}",
                "MoM": "{:+.1f}",
                "YoY": "{:+.1f}",
            },
            na_rep="—",
        ).map(lambda v: charts.status_cell_css(v, fills), subset=["Status"]),
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Consumer sentiment and its 10-year average")
    regimes = calc.regime_history(df)
    fig = charts.multi_line_chart(
        [
            {"x": regimes["Date"], "y": regimes["level"], "name": "Sentiment index"},
            {
                "x": regimes["Date"],
                "y": regimes["norm"].round(1),
                "name": "Trailing 10-year average",
                "dash": "dot",
            },
        ],
        height=420,
        yaxis_title="Index (1966 = 100)",
        shade_periods=periods,
    )
    st.plotly_chart(fig, use_container_width=True)
    st.caption(recessions.SOURCE)

# ---------- Expectations vs Current Conditions tab ----------
with tab_gap:
    gaps = calc.gap_history(df)
    st.subheader("Expectations vs Current Conditions")
    fig = charts.multi_line_chart(
        [
            {"x": gaps["Date"], "y": gaps["Expectations"], "name": "Expectations"},
            {
                "x": gaps["Date"],
                "y": gaps["Current Conditions"],
                "name": "Current Conditions",
            },
        ],
        height=380,
        yaxis_title="Index (1966 = 100)",
        shade_periods=periods,
    )
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Gap: Expectations minus Current Conditions")
    st.caption(
        "Expectations usually run below Current Conditions. A gap above zero, or "
        f"one {cfg.GAP_ZSCORE_NOTE:g} standard deviations from its 10-year average, "
        "is noted in the market read."
    )
    gap_avg = f"{cfg.GAP_COL} {cfg.NORM_LABEL}"
    fig = charts.multi_line_chart(
        [
            {"x": gaps["Date"], "y": gaps[cfg.GAP_COL], "name": "Gap"},
            {
                "x": gaps["Date"],
                "y": gaps[gap_avg].round(1),
                "name": "Trailing 10-year average",
                "dash": "dot",
            },
        ],
        height=320,
        yaxis_title="Points",
        shade_periods=periods,
        hline=0.0,
    )
    st.plotly_chart(fig, use_container_width=True)
    st.caption(recessions.SOURCE)

# ---------- Add This Month's Data tab ----------
if data_entry:
    with tab_update[0]:
        st.subheader("Add this month's final reading")
        st.caption(
            "UMich publishes a preliminary reading mid-month and the final at month-end; "
            "only finals are stored. Figures are saved to the local data file "
            f"(data/local/{cfg.HISTORY_FILE}), which is never committed."
        )
        with st.form("umcsi_update_form"):
            next_month = (df["Date"].max() + pd.DateOffset(months=1)).replace(day=1)
            report_date = st.date_input("Survey month", value=next_month)
            cols = st.columns(3)
            inputs = {
                col: cols[i].number_input(
                    col,
                    min_value=0.0,
                    max_value=200.0,
                    step=0.1,
                    value=None,
                    format="%.1f",
                )
                for i, col in enumerate(cfg.SERIES_COLS)
            }
            final = st.checkbox("These are UMich's final figures for the month")
            submitted = st.form_submit_button("Save this month")

        if submitted:
            missing = [c for c, v in inputs.items() if v is None]
            if not final:
                st.error("Not saved: only final readings are stored.")
            elif missing:
                st.error(f"Not saved: enter {', '.join(missing)}.")
            else:
                date = pd.Timestamp(report_date).replace(day=1)
                history = calc.add_month(df, date, inputs)
                history.to_csv(
                    calc.local_history_path(), index=False, date_format="%Y-%m-%d"
                )
                st.success(
                    f"Saved {date:%B %Y}. Refresh the page to see it reflected everywhere."
                )
