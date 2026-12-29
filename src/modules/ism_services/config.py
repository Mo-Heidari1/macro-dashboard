"""
ISM Services — series, constants, thresholds and labels.
Calculations (src/modules/ism_common) read everything from here.

Same design and thresholds as ISM Manufacturing, except where marked
DIFFERS FROM MANUFACTURING below.
"""

# ---------- data ----------
# Committed files in data/ism/. The source workbook stays in data/local/
# (git-ignored).
DATA_FOLDER = "ism"
HISTORY_FILE = "ism_services_history.csv"
SECTORS_FILE = "ism_services_sectors.csv"
# Full workbook, through Jun 2026; Jul-Nov 2026 were added with --months from
# the partial update workbook "ISM_Services_Jul-Nov-2026_extract.xlsx" (also
# in data/local/), so a full rebuild from this file alone would drop them.
SOURCE_WORKBOOK = "ISM_NonManufacturing_Index - updated.xlsx"
LICENCE = "A"  # committed from public releases, with attribution
# Attribution shown on the page as "Source: " + SOURCE (and quoted in the docs).
# Update the end month when new months are added.
SOURCE = (
    "ISM Services Report On Business (Institute for Supply Management). "
    "Jul 1997–Nov 2026: ISM monthly releases (ismworld.org), with historical data "
    "via Investing.com and Quandl."
)

# The page's manual-entry form is shown only when this flag is true in
# st.secrets or the environment; visitors otherwise see charts only.
DATA_ENTRY_FLAG = "ENABLE_DATA_ENTRY"

# Only sector rankings from this month on are committed; older rows, industry
# comment text and workbooks never are. DIFFERS FROM MANUFACTURING
# (2026-04-01): the Services workbook's last six months are Jan-Jun 2026.
SECTORS_START = "2026-01-01"

# ---------- source workbook layout (read by scripts/) ----------
# The workbook still uses ISM's former name, "Non-Manufacturing Index" (NMI);
# ISM now calls the headline the Services PMI.
# sheet -> (value column in that sheet, column in the CSV)
WORKBOOK_SHEETS = {
    "NMI": ("ISM Non-Manufacturing Index", "Services PMI"),
    "Business Activity": ("Business Activity", "Business Activity"),
    "New Orders": ("New Orders", "New Orders"),
    "Employment": ("Employment", "Employment"),
    "Deliveries": ("Deliveries", "Deliveries"),
    "Inventories": ("Inventories", "Inventories"),
    "Inventory Sentiment": ("Inventory Sentiment", "Inventory Sentiment"),
    "Order Backlog": ("Order Backlog", "Order Backlog"),
    "Prices": ("Prices", "Prices"),
    "Exports": ("Exports", "Exports"),
    "Imports": ("Imports", "Imports"),
}
# Sectors sheet block labels (as typed in the workbook) -> CSV category names
SECTOR_LABELS = {
    "ISM Non-Manuf": "Services PMI",
    "Business Activity": "Business Activity",
    "New  Orders": "New Orders",
    "EMPLOYMENT": "Employment",
    "DELIVERIES": "Deliveries",
    "INVENTORIES": "Inventories",
}
# Heat Map Summary column headers -> CSV columns (used only for validation;
# the sheet has no Inventory Sentiment column)
HEATMAP_LABELS = {
    "NMI": "Services PMI",
    "Business Activity": "Business Activity",
    "New Orders": "New Orders",
    "Employment": "Employment",
    "Deliveries": "Deliveries",
    "Inventories": "Inventories",
    "Prices": "Prices",
    "Order Backlog": "Order Backlog",
    "Exports": "Exports",
    "Imports": "Imports",
}
# Workbook cells known to be wrong, left blank on import:
# {(CSV column, "YYYY-MM-01"): reason}
BLANKED_CELLS = {
    ("Exports", "2015-12-01"): (
        "typed as 0 in the source workbook; a diffusion index cannot be 0"
    ),
}
REPORT_NAME = "ISM Services Report on Business"  # used in update_ism.py prompts

# ---------- page text (ui/ism_page.py) ----------
PAGE_KEY = "ism_services"
BROWSER_TITLE = "ISM Services — Macro Dashboard"
PAGE_TITLE = "ISM Services PMI"
HEADLINE_LABEL = "Services PMI"
COMPOSITE_TITLE = "Reconstructing the Services PMI from its components"
COMPOSITE_CAPTION = (
    "ISM's composite: Business Activity 25% + New Orders 25% + Employment 25% "
    "+ Supplier Deliveries 25%. The recomputed value won't match exactly — ISM "
    "seasonally adjusts the components — but it tracks closely, which shows how "
    "the index is built."
)

# The headline plus all 10 published sub-indices. The headline starts in
# Jan 2008 (ISM's Business Activity index was the headline before that); the
# sub-indices start in Jul 1997.
SUBINDEX_COLS = [
    "Services PMI",
    "Business Activity",
    "New Orders",
    "Employment",
    "Deliveries",
    "Inventories",
    "Inventory Sentiment",
    "Order Backlog",
    "Prices",
    "Exports",
    "Imports",
]

# ISM's Services PMI composite: four equally weighted components.
# DIFFERS FROM MANUFACTURING (a different formula, 30/25/20/15/10 there).
PMI_WEIGHTS = {
    "Business Activity": 0.25,
    "New Orders": 0.25,
    "Employment": 0.25,
    "Deliveries": 0.25,
}

# 50.0 separates expansion from contraction for every ISM diffusion index.
EXPANSION_THRESHOLD = 50.0
STATUS_LABELS = {
    "above": "Growth",
    "below": "Contraction",
    "at": "Neutral",
    "missing": "N/A",
}

# Summary-table change windows in calendar months.
SUMMARY_LOOKBACK_MONTHS = {"MoM": 1, "YoY": 12}

# ---------- signal ----------
INDICATOR = "ISM Services PMI"
REGION = "US"
TYPE = "leading"
SIGNAL_COL = "Services PMI"

DIRECTION_WINDOW = 3  # 3-month average vs the prior 3-month average
DIRECTION_BAND = 1.0  # averages within ±1.0 point of each other count as flat
DIRECTION_LABELS = {"up": "improving", "down": "deteriorating", "flat": "flat"}

ZSCORE_WINDOW_MONTHS = 120  # trailing 10 years
ZSCORE_MIN_PERIODS = 120  # a full 10 years

# Regime quadrant = headline level vs 50 x momentum trend, with hysteresis
# (same rules as Manufacturing): outside ±DIRECTION_BAND the trend is the sign
# of the 3m-vs-prior-3m change; inside it the prior month's trend carries
# forward, while the level side always follows the current reading. A level
# of exactly 50 counts as "above".
REGIME_LEVEL = 50.0
REGIMES = {
    ("above", "rising"): "Expansion",
    ("above", "falling"): "Slowdown",
    ("below", "falling"): "Contraction",
    ("below", "rising"): "Recovery",
}
REGIME_LABELS = list(REGIMES.values())

# Extreme = level strictly above 60 or below 45.
# DIFFERS FROM MANUFACTURING (55/45): the Services index sits higher (mean
# 54.5 since 2008, above 55 in 49% of months), so 55 would flag half of all
# readings; above 60 flags about 6% of months and below 45 about 4%.
EXTREME_HIGH = 60.0
EXTREME_LOW = 45.0

MARKET_READ = {
    "Expansion": (
        "Services activity is growing and gaining momentum: a sign of resilient "
        "consumer and business demand, supportive for equities and a source of "
        "upward pressure on yields."
    ),
    "Slowdown": (
        "Services activity is still growing but losing momentum, a late-cycle mix in "
        "which yields tend to peak and defensive sectors start to outperform."
    ),
    "Contraction": (
        "Services activity is shrinking and momentum is still worsening, a broad-based "
        "slowdown signal that supports duration and defensives."
    ),
    "Recovery": (
        "Services activity is still contracting but momentum has turned up, an "
        "early-cycle signal that tends to favour cyclicals and a steeper yield curve."
    ),
}

# Used instead of MARKET_READ when momentum is inside the band.
MARKET_READ_STABLE = {
    "Expansion": (
        "Momentum stable: services activity is above 50 and the 3-month average has "
        "moved less than a point, so the expansion read holds without adding a fresh "
        "signal for equities or yields."
    ),
    "Slowdown": (
        "Momentum stable: services activity is above 50 and the last decisive move "
        "was down, so the late-cycle read holds until momentum turns."
    ),
    "Contraction": (
        "Momentum stable: services activity is below 50 and the last decisive move "
        "was down, so the defensive read holds until momentum turns."
    ),
    "Recovery": (
        "Momentum stable: services activity is below 50 and the last decisive move "
        "was up, so the early-cycle read holds while momentum stays positive."
    ),
}

# Prefix to market_read when the latest reading is at least PEAK_NOTE_MIN_DROP
# points below its high of the last PEAK_WINDOW_MONTHS months (current month
# included). Text only.
PEAK_WINDOW_MONTHS = 3
PEAK_NOTE_MIN_DROP = 1.0  # matches DIRECTION_BAND; smaller pullbacks get no note
PEAK_NOTES = {
    "rising": "3-month average rising, but off the {month} peak ({peak:.1f}).",
    "falling": "3-month average falling, and off the {month} peak ({peak:.1f}).",
    "stable": "Off the {month} peak ({peak:.1f}).",
}
