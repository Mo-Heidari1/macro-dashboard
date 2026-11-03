"""
Shared Streamlit page for the ISM diffusion-index modules (Manufacturing,
Services): headline trend, signal row, sub-index table and heatmap, sector
growth/contraction table, composite check, and a monthly data-entry form
shown only when ENABLE_DATA_ENTRY is set.

Each page under pages/ calls render(cfg) with its module's config, which
supplies the series, thresholds, labels and page text.
"""

from types import ModuleType

import pandas as pd
import streamlit as st

from src.core import charts, paths
from src.core.credentials import flag_enabled
from src.core.signals import format_zscore
from src.core.transforms import last_complete_row, last_valid
from src.modules.ism_common import calculations as calc


def render(cfg: ModuleType) -> None:
    """Draw the full ISM page for the module described by `cfg`."""
    cols_all = cfg.SUBINDEX_COLS
    headline = cfg.SIGNAL_COL
    recomputed = f"Recomputed {headline}"

    st.set_page_config(page_title=cfg.BROWSER_TITLE, layout="wide")
    st.title(cfg.PAGE_TITLE)

    df = calc.load_history(cfg)
    sectors = calc.load_sectors(cfg)
    latest_date = df["Date"].max()
    pmi_date, latest_pmi = last_valid(df, headline)
    complete_i = last_complete_row(df, cols_all)
    complete_date = df["Date"].iloc[complete_i] if complete_i is not None else pmi_date
    st.caption(
        f"As of {complete_date:%B %Y} (latest month with all {len(cols_all)} series) · "
        f"monthly · {len(df):,} observations since {df['Date'].min():%Y}"
    )
    st.caption(f"Source: {cfg.SOURCE}")

    col1, col2 = st.columns([1, 3])
    col1.metric(cfg.HEADLINE_LABEL, f"{latest_pmi:.1f}", calc.classify(latest_pmi, cfg))
    col1.caption(f"As of {pmi_date:%B %Y}")
    sig = calc.get_signal(df, cfg)
    s1, s2, s3 = col2.columns(3)
    s1.metric("Regime", sig["regime"])
    s2.metric("Momentum (3m vs prior 3m)", sig["direction"])
    s3.metric("Z-score vs 10y", format_zscore(sig["zscore"]))
    extreme = (
        f" Extreme reading (above {cfg.EXTREME_HIGH:g} or below {cfg.EXTREME_LOW:g})."
    )
    col2.caption(sig["market_read"] + (extreme if sig["extreme"] else ""))

    # Manual entry changes the committed data file, so it is off unless the
    # ENABLE_DATA_ENTRY flag is set (st.secrets or environment).
    data_entry = flag_enabled(cfg.DATA_ENTRY_FLAG, st.secrets)
    tab_names = ["Overview", "Sub-Index Heatmap", "Sector Breakdown", "Composite Check"]
    if data_entry:
        tab_names.append("Add This Month's Data")
    tab_overview, tab_heatmap, tab_sectors, tab_composite, *tab_update = st.tabs(
        tab_names
    )

    # ---------- Overview tab ----------
    with tab_overview:
        st.subheader("Current sub-index values and changes")
        s = calc.summary_table(df, cfg)

        st.dataframe(
            s.style.format(
                {"Current": "{:.1f}", "MoM": "{:+.1f}", "YoY": "{:+.1f}"}
            ).map(charts.status_cell_css, subset=["Status"]),
            use_container_width=True,
            hide_index=True,
        )

        st.subheader("History — pick a sub-index")
        sub_pick = st.selectbox("Sub-Index", cols_all, index=0)
        hist = df[["Date", sub_pick]].dropna()
        fig = charts.line_chart(
            hist["Date"],
            hist[sub_pick],
            sub_pick,
            height=400,
            yaxis_title=sub_pick,
            hline=cfg.EXPANSION_THRESHOLD,
            hline_annotation="50 = expansion/contraction line",
        )
        st.plotly_chart(fig, use_container_width=True)

    # ---------- Sub-Index Heatmap tab ----------
    with tab_heatmap:
        st.subheader("Sub-index heatmap")
        n_months = st.slider(
            "Months to show",
            min_value=12,
            max_value=min(120, len(df)),
            value=36,
            step=12,
        )
        hm = calc.heatmap_data(df, cfg, n_months)
        fig = charts.heatmap_chart(
            hm.T.values,
            hm.index.strftime("%Y-%m"),
            hm.columns,
            zmid=cfg.EXPANSION_THRESHOLD,
            colorbar_title="Index",
            hovertemplate="%{y} — %{x}: %{z:.1f}<extra></extra>",
            height=500,
        )
        st.plotly_chart(fig, use_container_width=True)

    # ---------- Sector Breakdown tab ----------
    with tab_sectors:
        st.subheader("Industry growth/contraction by category")
        available_months = sorted(sectors["Date"].unique(), reverse=True)
        st.caption(
            f"As of {pd.Timestamp(available_months[0]):%B %Y} "
            "(latest month with sector data)"
        )
        available_categories = sorted(sectors["Category"].unique())
        col_a, col_b = st.columns(2)
        month_pick = col_a.selectbox(
            "Month",
            available_months,
            format_func=lambda d: pd.Timestamp(d).strftime("%B %Y"),
        )
        category_pick = col_b.selectbox(
            "Category",
            available_categories,
            index=available_categories.index(headline)
            if headline in available_categories
            else 0,
        )
        ranked = calc.sector_rankings(sectors, month_pick, category_pick)
        if ranked.empty:
            st.info("No sector data for this month/category combination.")
        else:
            st.dataframe(
                ranked.style.map(charts.status_cell_css, subset=["Direction"]),
                use_container_width=True,
                hide_index=True,
            )

    # ---------- Composite Check tab ----------
    with tab_composite:
        st.subheader(cfg.COMPOSITE_TITLE)
        st.caption(cfg.COMPOSITE_CAPTION)
        recomp = calc.recompute_composite(df, cfg).tail(24)
        fig = charts.multi_line_chart(
            [
                {
                    "x": recomp["Date"],
                    "y": recomp[headline],
                    "name": f"Published {headline}",
                },
                {
                    "x": recomp["Date"],
                    "y": recomp[recomputed],
                    "name": recomputed,
                    "dash": "dot",
                },
            ],
            height=400,
            yaxis_title="Index",
        )
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(
            recomp.style.format(
                {headline: "{:.1f}", recomputed: "{:.1f}", "Diff": "{:+.1f}"}
            ),
            use_container_width=True,
            hide_index=True,
        )

    # ---------- Add This Month's Data tab ----------
    if data_entry:
        with tab_update[0]:
            st.subheader("Add this month's ISM report")
            st.caption(
                "ISM publishes no free data API. Type in the figures from the monthly "
                "Report On Business on ismworld.org; they are saved to the committed "
                f"data file (data/{cfg.DATA_FOLDER}/{cfg.HISTORY_FILE}), so commit it "
                "to publish them."
            )
            with st.form(f"{cfg.PAGE_KEY}_update_form"):
                next_month = (latest_date + pd.DateOffset(months=1)).replace(day=1)
                report_date = st.date_input("Report month", value=next_month)
                cols = st.columns(3)
                inputs = {}
                for i, sub in enumerate(cols_all):
                    inputs[sub] = cols[i % 3].number_input(
                        sub,
                        min_value=0.0,
                        max_value=100.0,
                        step=0.1,
                        value=None,
                        format="%.1f",
                    )
                submitted = st.form_submit_button("Save this month")

            if submitted:
                date = pd.Timestamp(report_date).replace(day=1)
                new_row = {"Date": date, **inputs}
                history = df[df["Date"] != date]
                history = pd.concat(
                    [history, pd.DataFrame([new_row])], ignore_index=True
                )
                history = history.sort_values("Date").reset_index(drop=True)
                out_path = paths.dataset_path(cfg.DATA_FOLDER, cfg.HISTORY_FILE)
                history.to_csv(out_path, index=False)
                st.success(
                    f"Saved {date.strftime('%B %Y')}. "
                    "Refresh the page to see it reflected everywhere."
                )
