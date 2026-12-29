"""
COT Positioning (CFTC Commitments of Traders) — calculation layer.

Pure functions: DataFrames in, DataFrames out. Contracts, thresholds and
labels come from config.py.
- from_cftc() / merge_reports(): CFTC report rows -> the stored long table
  (Date, Market, Code, OpenInterest, ManagerLongs, ManagerShorts), and
  appending a refresh with every revised value listed
- add_ratios() / weekly(): net and gross managed-money positions as % of
  open interest, one report per week
- signal_history() / get_signal() / get_signals(): trailing 3-year
  percentile and z-score of net % OI, 4-week change, crowded long / short
- summary_table() / recent_table(): the all-market tables on the page
- parse_workbook(), compare_values(), identify_contracts(),
  quality_report(): validation helpers for scripts/validate_cot.py

Data cadence: WEEKLY (Tuesday data) from 2006-06-13, twice weekly (Monday
and Wednesday data) since December 2026. Committed in data/cot/ (public
domain, CFTC).
"""

import numpy as np
import pandas as pd

from src.core import paths
from src.core.signals import direction_label
from src.modules.cot import config as cfg

# ---------- loading and building ----------


def history_path() -> str:
    """Path of the committed history CSV (data/cot/cot_positions.csv)."""
    return paths.dataset_path(cfg.DATA_FOLDER, cfg.HISTORY_FILE)


def load_history(path: str | None = None) -> pd.DataFrame:
    """Load the stored reports (default: the committed CSV), sorted."""
    df = pd.read_csv(path or history_path(), parse_dates=["Date"], dtype={"Code": str})
    return df.sort_values(["Date", "Market"]).reset_index(drop=True)


def market_codes() -> dict[str, str]:
    """CFTC contract code -> market name, for the contracts in MARKETS."""
    return {spec["code"]: market for market, spec in cfg.MARKETS.items()}


def cftc_files(last_year: int) -> list[str]:
    """CFTC annual Combined report files from 2006 through `last_year`."""
    years = range(cfg.CFTC_FIRST_YEAR_FILE, last_year + 1)
    return [cfg.CFTC_HIST_FILE] + [cfg.CFTC_YEAR_FILE.format(year=y) for y in years]


def from_cftc(report: pd.DataFrame) -> pd.DataFrame:
    """
    Parsed CFTC rows (Date, Code and the value columns, any contracts) as
    the stored table: the MARKETS contracts only, each from its "start"
    date, one row per market and report date, values as integers.
    """
    codes = market_codes()
    out = report[report["Code"].isin(codes)].copy()
    out["Market"] = out["Code"].map(codes)
    starts = {
        m: pd.Timestamp(s.get("start", "1900-01-01")) for m, s in cfg.MARKETS.items()
    }
    out = out[out["Date"] >= out["Market"].map(starts)]
    if out.duplicated(["Date", "Market"]).any():
        raise ValueError("CFTC rows repeat a market and report date")
    out = out.dropna(subset=cfg.VALUE_COLS)
    if (out[cfg.VALUE_COLS] % 1 != 0).any().any():
        raise ValueError("CFTC positions should be whole contracts")
    out[cfg.VALUE_COLS] = out[cfg.VALUE_COLS].astype("int64")
    return out[cfg.COLUMNS].sort_values(["Date", "Market"]).reset_index(drop=True)


def merge_reports(
    history: pd.DataFrame, fresh: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Append `fresh` reports onto `history`. Returns (merged, revisions):
    where a market and date is in both, CFTC's fresh values win, and each
    changed value is listed in `revisions` (Date, Market, Field, Old, New).
    """
    keys = ["Date", "Market"]
    both = history.merge(fresh, on=keys, suffixes=("_old", "_new"))
    revisions = []
    for col in ["Code", *cfg.VALUE_COLS]:
        changed = both[both[f"{col}_old"] != both[f"{col}_new"]]
        for _, r in changed.iterrows():
            revisions.append(
                {
                    "Date": r["Date"],
                    "Market": r["Market"],
                    "Field": col,
                    "Old": r[f"{col}_old"],
                    "New": r[f"{col}_new"],
                }
            )
    merged = pd.concat([history, fresh], ignore_index=True)
    merged = merged.drop_duplicates(keys, keep="last")
    merged = merged[cfg.COLUMNS].sort_values(keys).reset_index(drop=True)
    columns = ["Date", "Market", "Field", "Old", "New"]
    return merged, pd.DataFrame(revisions, columns=columns)


# ---------- derived series ----------


def add_ratios(df: pd.DataFrame) -> pd.DataFrame:
    """
    Copy of `df` with NET_COL = (longs - shorts) / open interest and
    GROSS_COL = (longs + shorts) / open interest, both in %. Rows missing
    any value (or with zero open interest) get NaN.
    """
    out = df.copy()
    oi = out["OpenInterest"].where(out["OpenInterest"] > 0)
    longs, shorts = out["ManagerLongs"], out["ManagerShorts"]
    out[cfg.NET_COL] = (longs - shorts) / oi * 100
    out[cfg.GROSS_COL] = (longs + shorts) / oi * 100
    return out


def weekly(df: pd.DataFrame) -> pd.DataFrame:
    """
    One report per market per Monday-to-Sunday week: the latest complete
    one (rows missing a value are skipped, so a gap never hides an earlier
    complete report). Adds "Week" (pandas weekly Period) and the ratios.
    """
    out = add_ratios(df.dropna(subset=cfg.VALUE_COLS))
    out = out[out[cfg.NET_COL].notna()]
    out["Week"] = out["Date"].dt.to_period(cfg.WEEK_PERIOD)
    out = out.sort_values(["Market", "Date"]).groupby(["Market", "Week"]).tail(1)
    return out.reset_index(drop=True)


def positions_history(df: pd.DataFrame, market: str) -> pd.DataFrame:
    """One market's weekly managed-money longs and shorts, each as % of open interest."""
    wk = weekly(df[df["Market"] == market])
    oi = wk["OpenInterest"]
    return pd.DataFrame(
        {
            "Date": wk["Date"],
            "Longs % OI": wk["ManagerLongs"] / oi * 100,
            "Shorts % OI": wk["ManagerShorts"] / oi * 100,
        }
    ).reset_index(drop=True)


def midrank_percentile(window: np.ndarray) -> float:
    """
    Percentile of the window's last value within the window (NaNs
    ignored), counting ties as half: 100 * (below + 0.5 * equal) / n. The
    lowest and highest of n values sit equally far from 0 and 100.
    """
    values = window[~np.isnan(window)]
    current = window[-1]
    if np.isnan(current) or len(values) == 0:
        return np.nan
    below = np.sum(values < current)
    equal = np.sum(values == current)
    return float(100 * (below + 0.5 * equal) / len(values))


def _position_label(weeks: float, gross_avg: float, pctile: float) -> str:
    """Regime label from window length, gross share and percentile."""
    if pd.isna(weeks) or weeks < cfg.MIN_WEEKS:
        return cfg.REGIMES["short_history"]
    if gross_avg < cfg.THIN_GROSS_PCT:
        return cfg.REGIMES["thin"]
    if round(pctile, 6) >= cfg.CROWDED_LONG_PCTILE:
        return cfg.REGIMES["long"]
    if round(pctile, 6) <= cfg.CROWDED_SHORT_PCTILE:
        return cfg.REGIMES["short"]
    return cfg.REGIMES["neutral"]


def signal_history(df: pd.DataFrame, market: str) -> pd.DataFrame:
    """
    Week-by-week positioning for one market, on consecutive weeks (a week
    with no complete report is a row of NaN, so windows count calendar
    weeks): Week, Date (report date), net and gross % OI, then over the
    trailing WINDOW_WEEKS: Weeks (complete weeks in the window), Pctile,
    Z, P10 / P90 (rolling 10th / 90th percentiles, for charts), GrossAvg,
    plus Change (net vs CHANGE_WEEKS weeks earlier) and Position (label).
    """
    wk = weekly(df[df["Market"] == market])
    if wk.empty:
        raise ValueError(f"No complete reports for {market!r}")
    weeks = pd.period_range(wk["Week"].min(), wk["Week"].max(), freq=cfg.WEEK_PERIOD)
    out = wk.set_index("Week").reindex(weeks)
    out.index.name = "Week"
    out = out[["Date", cfg.NET_COL, cfg.GROSS_COL]].reset_index()

    net = out[cfg.NET_COL]
    roll = net.rolling(cfg.WINDOW_WEEKS, min_periods=1)
    out["Weeks"] = roll.count()
    full = net.rolling(cfg.WINDOW_WEEKS, min_periods=cfg.MIN_WEEKS)
    out["Pctile"] = full.apply(midrank_percentile, raw=True)
    out["Z"] = (net - full.mean()) / full.std(ddof=1)
    out["P10"] = full.quantile(cfg.CROWDED_SHORT_PCTILE / 100)
    out["P90"] = full.quantile(cfg.CROWDED_LONG_PCTILE / 100)
    out["GrossAvg"] = out[cfg.GROSS_COL].rolling(cfg.WINDOW_WEEKS, min_periods=1).mean()
    out["Change"] = net - net.shift(cfg.CHANGE_WEEKS)
    out["Position"] = [
        _position_label(w, g, p) if not pd.isna(n) else None
        for w, g, p, n in zip(out["Weeks"], out["GrossAvg"], out["Pctile"], net)
    ]
    return out


def _float_or_none(value, digits: int) -> float | None:
    """`value` rounded to `digits` as a float, or None if missing."""
    return None if pd.isna(value) else round(float(value), digits)


def get_signal(df: pd.DataFrame, market: str = "Gold") -> dict:
    """
    One market's positioning in the shared signal schema, as of its last
    week with a complete report (walking back past missing weeks). Level
    is net % OI; change is the 4-week change; z-score is vs the trailing
    3 years (WINDOW_WEEKS); regime is the position label; extreme when
    crowded long or short.
    """
    hist = signal_history(df, market)
    last = hist[hist[cfg.NET_COL].notna()].iloc[-1]
    change = _float_or_none(last["Change"], 4)
    regime = last["Position"]
    has_history = regime != cfg.REGIMES["short_history"]
    return {
        "indicator": cfg.INDICATOR.format(market=market),
        "region": cfg.REGION,
        "type": cfg.TYPE,
        "as_of": last["Date"].strftime("%Y-%m-%d"),
        "level": round(float(last[cfg.NET_COL]), 4),
        "change": change,
        "zscore": _float_or_none(last["Z"], 2) if has_history else None,
        "direction": direction_label(change, cfg.DIRECTION_BAND, cfg.DIRECTION_LABELS),
        "regime": regime,
        "market_read": cfg.MARKET_READ[regime],
        "extreme": regime in (cfg.REGIMES["long"], cfg.REGIMES["short"]),
    }


def get_signals(df: pd.DataFrame) -> list[dict]:
    """get_signal() for every market in MARKETS, in config order."""
    return [get_signal(df, market) for market in cfg.MARKETS]


def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """
    One row per market (config order): group, as-of report date, net % OI,
    its 4-week change, 3-year percentile and z-score, managed money's
    average gross share of open interest over the window, and position.
    """
    rows = []
    for market, spec in cfg.MARKETS.items():
        hist = signal_history(df, market)
        last = hist[hist[cfg.NET_COL].notna()].iloc[-1]
        rows.append(
            {
                "Group": spec["group"],
                "Market": market,
                "As of": last["Date"].strftime("%Y-%m-%d"),
                "Net % OI": round(float(last[cfg.NET_COL]), 2),
                "4w change (pp)": _float_or_none(last["Change"], 2),
                "3y percentile": _float_or_none(last["Pctile"], 1),
                "Z-score (3y)": _float_or_none(last["Z"], 2),
                "MM gross % OI (3y avg)": round(float(last["GrossAvg"]), 1),
                "Position": last["Position"],
            }
        )
    return pd.DataFrame(rows)


def recent_table(
    df: pd.DataFrame, weeks: int = cfg.SUMMARY_RECENT_WEEKS
) -> pd.DataFrame:
    """Net % OI for the last `weeks` weeks: one row per market, one column per week."""
    wk = weekly(df)
    last_weeks = sorted(wk["Week"].unique())[-weeks:]
    wk = wk[wk["Week"].isin(last_weeks)]
    table = wk.pivot(index="Market", columns="Week", values=cfg.NET_COL)
    table = table.reindex([m for m in cfg.MARKETS if m in table.index])
    table.columns = [
        wk.loc[wk["Week"] == w, "Date"].max().strftime("%Y-%m-%d")
        for w in table.columns
    ]
    return table.round(2).reset_index()


# ---------- validation helpers (scripts/validate_cot.py) ----------


def parse_workbook(raw: pd.DataFrame) -> pd.DataFrame:
    """
    The workbook's raw sheet (first column the report date, then one
    "<Market> - <Field>" column per market and field; other columns are
    ignored) as one row per market and date with values in every field.
    """
    date_col = raw.columns[0]
    raw = raw[pd.to_datetime(raw[date_col], errors="coerce").notna()]
    parts = []
    for col in raw.columns[1:]:
        if not isinstance(col, str) or " - " not in col:
            continue
        market, field = col.rsplit(" - ", 1)
        if field not in cfg.WORKBOOK_FIELDS:
            continue
        parts.append(
            pd.DataFrame(
                {
                    "Date": pd.to_datetime(raw[date_col]),
                    "Market": market,
                    "Field": cfg.WORKBOOK_FIELDS[field],
                    "Value": pd.to_numeric(raw[col], errors="coerce"),
                }
            )
        )
    long = pd.concat(parts, ignore_index=True)
    wide = long.pivot_table(
        index=["Date", "Market"], columns="Field", values="Value", aggfunc="first"
    )
    wide = wide.dropna(subset=cfg.VALUE_COLS).reset_index()
    wide.columns.name = None
    return wide[["Date", "Market", *cfg.VALUE_COLS]]


def compare_values(
    ours: pd.DataFrame, source: pd.DataFrame, keys: list[str], cols: list[str]
) -> tuple[dict, pd.DataFrame]:
    """
    Compare `cols` of two tables row by row on `keys`. Returns (counts,
    mismatched rows): counts of rows and values compared, values that
    differ, and rows found on only one side.
    """
    both = ours.merge(
        source, on=keys, how="outer", suffixes=("", "_src"), indicator=True
    )
    matched = both[both["_merge"] == "both"]
    differ = pd.DataFrame(
        {c: matched[c].astype(float) != matched[f"{c}_src"].astype(float) for c in cols}
    )
    counts = {
        "rows compared": len(matched),
        "values compared": len(matched) * len(cols),
        "mismatches": int(differ.to_numpy().sum()),
        "only in ours": int((both["_merge"] == "left_only").sum()),
        "only in source": int((both["_merge"] == "right_only").sum()),
    }
    return counts, matched[differ.any(axis=1)]


def identify_contracts(target: pd.DataFrame, report: pd.DataFrame) -> pd.DataFrame:
    """
    Brute-force exact matching: for each target row (Date, Market and the
    three values), every CFTC contract in `report` that week whose open
    interest, longs and shorts are all equal. Adds "Codes" (sorted tuple,
    empty when none match).
    """
    key = ["Date", *cfg.VALUE_COLS]
    found = (
        report.dropna(subset=cfg.VALUE_COLS)
        .astype({c: "int64" for c in cfg.VALUE_COLS})
        .groupby(key)["Code"]
        .agg(lambda s: tuple(sorted(set(s))))
    )
    t = target.astype({c: "int64" for c in cfg.VALUE_COLS})
    idx = pd.MultiIndex.from_frame(t[key])
    out = target.copy()
    out["Codes"] = [found.get(k, ()) for k in idx]
    return out


def quality_report(df: pd.DataFrame) -> dict:
    """
    Data-quality counts on the stored table: duplicate market-dates,
    missing or negative values, longs + shorts above open interest, weeks
    with no report per market (between its first and last), and the
    weeks holding more than one report.
    """
    wk = df["Date"].dt.to_period(cfg.WEEK_PERIOD)
    gaps = {}
    for market, g in df.groupby("Market"):
        weeks = wk[g.index]
        span = pd.period_range(weeks.min(), weeks.max(), freq=cfg.WEEK_PERIOD)
        gaps[market] = len(span.difference(pd.PeriodIndex(weeks.unique())))
    per_week = df.assign(Week=wk).groupby(["Market", "Week"]).size()
    multi = sorted({str(w) for (_, w), n in per_week.items() if n > 1})
    return {
        "rows": len(df),
        "duplicate market-dates": int(df.duplicated(["Date", "Market"]).sum()),
        "missing values": int(df[cfg.VALUE_COLS].isna().sum().sum()),
        "negative values": int((df[cfg.VALUE_COLS] < 0).sum().sum()),
        "longs + shorts above OI": int(
            (df["ManagerLongs"] + df["ManagerShorts"] > df["OpenInterest"]).sum()
        ),
        "weeks with no report": gaps,
        "weeks with two or more reports": multi,
    }
