"""
UMich Consumer Sentiment (UMCSI) — series, constants, thresholds and labels.
Calculations read everything from here; nothing is hardcoded there.

Every threshold in the signal section is NEW with this module (none is
inherited from another module); each is marked "NEW".
"""

# ---------- data and licence ----------
# Licence R (restricted): the University of Michigan's usage agreement
# (data.sca.isr.umich.edu/agreement.php) asks anyone redistributing the data
# via a dashboard to contact umsurvey@umich.edu first. Until permission is
# granted, UMCSI data lives only in data/local/ (git-ignored): no committed
# CSV, no sample file, no real values in committed tests. The public app
# shows LICENCE_PENDING_NOTE instead of the data.
LICENCE = "R"
HISTORY_FILE = "umcsi_history.csv"  # data/local/ only
SERIES_COLS = ["Sentiment", "Expectations", "Current Conditions"]
START = "1978-01-01"  # monthly for all three series from here

# Required attribution (UMich usage agreement), shown wherever data is shown.
# Update the end year each January.
ATTRIBUTION = (
    "Surveys of Consumers, Survey Research Center, University of Michigan. "
    "Copyright © 1946–2026 The Regents of the University of Michigan."
)
SOURCE = (
    f"{ATTRIBUTION} Final monthly readings (preliminary mid-month readings are "
    "never stored); headline cross-checked against FRED series UMCSENT."
)
LICENCE_PENDING_NOTE = (
    "Licence pending: the University of Michigan asks dashboards that "
    "redistribute its Surveys of Consumers data to request permission first. "
    "Until that is granted, this page runs only on a local copy of the data, "
    "so the public app shows no UMCSI values."
)

# Source files (all kept in data/local/, read by scripts/):
# - the hand-maintained workbook (Jan 1978 to Jun 2026)
SOURCE_WORKBOOK = "my-UMCSI.xlsx"
WORKBOOK_SHEET = "UMCSI-Exp-CC"
WORKBOOK_COLUMNS = {  # workbook header -> CSV column
    "UMCSI": "Sentiment",
    "Expectations Index": "Expectations",
    "Current Conditions Index": "Current Conditions",
}
# Workbook cells holding the preliminary reading rather than UMich's final:
# left empty on import, so the final from UMich's files fills them (the
# validation lists each one). Positions only; no values are stored here.
PRELIMINARY_CELLS = {
    ("Sentiment", "2000-01-01"): "preliminary reading; UMich final used",
    ("Current Conditions", "2001-01-01"): "preliminary reading; UMich final used",
    ("Sentiment", "2017-06-01"): "preliminary reading; UMich final used",
    ("Expectations", "2017-06-01"): "preliminary reading; UMich final used",
    ("Current Conditions", "2017-06-01"): "preliminary reading; UMich final used",
}
# - UMich's own monthly tables (finals, all three series), downloaded from
#   https://www.sca.isr.umich.edu/tables.html into data/local/
UMICH_FILES = {  # file -> {UMich column: CSV column}
    "tbmics.csv": {"ICS_ALL": "Sentiment"},
    "tbmiccice.csv": {"ICE": "Expectations", "ICC": "Current Conditions"},
}
UMICH_URL = "https://www.sca.isr.umich.edu/files/{file}"
# - FRED: headline only, held one month behind UMich at UMich's request
FRED_SERIES = "UMCSENT"

# The page's manual-entry form is shown only when this flag is true in
# st.secrets or the environment, and only when local data exists.
DATA_ENTRY_FLAG = "ENABLE_DATA_ENTRY"

# ---------- signal ----------
INDICATOR = "UMich Consumer Sentiment"
REGION = "US"
TYPE = "leading"
SIGNAL_COL = "Sentiment"
GAP_COL = "Gap"  # Expectations minus Current Conditions

# NEW: 3-month average vs the prior 3-month average, flat within ±2.0
# points. Sentiment is noisier than the ISM PMIs: ±1.0 would count only
# about a fifth of months as flat, ±2.0 gives a share close to ISM's.
DIRECTION_WINDOW = 3
DIRECTION_BAND = 2.0
DIRECTION_LABELS = {"up": "improving", "down": "deteriorating", "flat": "flat"}

ZSCORE_WINDOW_MONTHS = 120  # trailing 10 years, current month included
ZSCORE_MIN_PERIODS = 120  # a full 10 years

# NEW: the regime compares the level with its trailing 10-year average (the
# "norm"), not a fixed line, because sentiment has run lower since 2020.
# The norm uses the same 120-month window as the z-score, so "above" means
# z >= 0. With less than 10 years of history the norm is the average of
# all months so far. A level equal to the norm counts as "above".
NORM_WINDOW_MONTHS = 120
NORM_LABEL = "10y avg"

# Regime quadrant = level vs norm x momentum trend, with the same hysteresis
# as ISM (src/core/transforms.momentum_trend): inside ±DIRECTION_BAND the
# prior month's trend carries forward.
REGIMES = {
    ("above", "rising"): "Upbeat",
    ("above", "falling"): "Cooling",
    ("below", "falling"): "Depressed",
    ("below", "rising"): "Rebounding",
}
REGIME_LABELS = list(REGIMES.values())

# NEW: extreme = |z-score vs trailing 10y| >= 2.0, on the z-score as shown
# (2 dp), so the flag always agrees with the page (about 8% of months since
# 1988; 1.5 would flag about a quarter). The gap note uses its z-score the
# same way.
EXTREME_ZSCORE = 2.0

# NEW: the market read adds a note on the Expectations - Current Conditions
# gap when its z-score vs its own trailing 10 years is at or beyond ±1.5,
# or whenever Expectations exceed Current Conditions (rare: about 3% of
# months since 1978).
GAP_ZSCORE_NOTE = 1.5
GAP_NOTES = {
    "high": (
        "Expectations are unusually strong relative to current conditions "
        "(gap {gap:+.1f} vs a 10-year average of {norm:+.1f})."
    ),
    "low": (
        "Expectations are unusually weak relative to current conditions "
        "(gap {gap:+.1f} vs a 10-year average of {norm:+.1f})."
    ),
    "positive": (
        "Expectations are running above current conditions (gap {gap:+.1f}), "
        "which is rare."
    ),
}

MARKET_READ = {
    "Upbeat": (
        "Households are more confident than their 10-year norm and getting more so: "
        "supportive for consumer spending and cyclical equities, and a source of upward "
        "pressure on yields."
    ),
    "Cooling": (
        "Sentiment is still above its 10-year norm but falling, an early warning on "
        "consumer spending that tends to favour defensives over consumer cyclicals."
    ),
    "Depressed": (
        "Sentiment is below its 10-year norm and still falling: a headwind for consumer "
        "discretionary stocks and supportive for duration."
    ),
    "Rebounding": (
        "Sentiment is below its 10-year norm but recovering, which has tended to come "
        "before firmer spending and favours cyclicals over defensives."
    ),
}

# Used instead of MARKET_READ when momentum is inside the band.
MARKET_READ_STABLE = {
    "Upbeat": (
        "Momentum stable: sentiment is above its 10-year norm and the 3-month average "
        "has moved less than 2 points, so the upbeat read holds without a fresh signal."
    ),
    "Cooling": (
        "Momentum stable: sentiment is above its 10-year norm and the last decisive move "
        "was down, so the cautious read on consumer spending holds until momentum turns."
    ),
    "Depressed": (
        "Momentum stable: sentiment is below its 10-year norm and the last decisive move "
        "was down, so the defensive read holds until momentum turns."
    ),
    "Rebounding": (
        "Momentum stable: sentiment is below its 10-year norm and the last decisive move "
        "was up, so the recovery read holds while momentum stays positive."
    ),
}

# ---------- summary table ----------
SUMMARY_LOOKBACK_MONTHS = {"MoM": 1, "YoY": 12}
STATUS_LABELS = {"above": "Above 10y avg", "below": "Below 10y avg", "missing": "N/A"}
# Status label -> shared fill key in charts.STATUS_CELL_FILLS
STATUS_FILLS = {"Above 10y avg": "Growth", "Below 10y avg": "Contraction"}

# ---------- page text ----------
BROWSER_TITLE = "Consumer Sentiment — Macro Dashboard"
PAGE_TITLE = "UMich Consumer Sentiment"
WHY_IT_MATTERS = (
    "The University of Michigan survey asks about 1,000 households each month how they "
    "see their own finances and the economy, now and over the next year. Consumer "
    "spending is about two-thirds of US GDP, so a lasting shift in sentiment tends to "
    "show up in spending and hiring later. The gap between Expectations and Current "
    "Conditions shows whether households think things will get better or worse from here."
)
