"""
COT Positioning (CFTC Commitments of Traders) — contracts, constants,
thresholds and labels. Calculations read everything from here; nothing is
hardcoded there.

Every threshold in the signal section is NEW with this module (none is
inherited from another module); each is marked "NEW".
"""

# ---------- data and licence ----------
# Licence P: CFTC information is in the public domain; CFTC asks for
# appropriate acknowledgement (the SOURCE line) and that its seal is not
# used (https://www.cftc.gov/WebPolicy/index.htm). No CFTC seal or logo is
# shown anywhere in the app.
LICENCE = "P"
DATA_FOLDER = "cot"
HISTORY_FILE = "cot_positions.csv"
VALUE_COLS = ["OpenInterest", "ManagerLongs", "ManagerShorts"]
COLUMNS = ["Date", "Market", "Code", *VALUE_COLS]

# The one source line shown on the page and quoted in the docs, as
# "Source: " + SOURCE.
SOURCE = (
    "U.S. Commodity Futures Trading Commission (CFTC), Commitments of Traders, "
    "Disaggregated Futures-and-Options Combined reports (managed money "
    "positions), weekly."
)

# ---------- CFTC sources (used by scripts/, never by the app) ----------
# Annual Disaggregated Futures-and-Options Combined files ("Historical
# Compressed"), cached git-ignored in data/local/cftc/.
CFTC_HISTORY_URL = "https://www.cftc.gov/files/dea/history/{file}"
CFTC_HIST_FILE = "com_disagg_txt_hist_2006_2016.zip"  # 2006-06-13 to 2016
CFTC_YEAR_FILE = "com_disagg_txt_{year}.zip"  # one file per year from 2017
CFTC_FIRST_YEAR_FILE = 2017
CACHE_SUBFOLDER = "cftc"  # data/local/cftc/
# CFTC public reporting API (Socrata), the same report as a second source.
CFTC_API_URL = "https://publicreporting.cftc.gov/resource/kh3c-gbw2.json"
# Source field -> CSV column, the same in the annual files and the API
# (the API spells them in lower case).
CFTC_FIELDS = {
    "Report_Date_as_YYYY-MM-DD": "Date",
    "CFTC_Contract_Market_Code": "Code",
    "Open_Interest_All": "OpenInterest",
    "M_Money_Positions_Long_All": "ManagerLongs",
    "M_Money_Positions_Short_All": "ManagerShorts",
}
CFTC_NAME_FIELD = "Market_and_Exchange_Names"

# ---------- markets ----------
# One fixed CFTC contract code per market (identified by exact matching on
# open interest, longs and shorts, never by name). "start" is the first
# report kept, where the contract starts later than the 2006 history.
GROUPS = ["Energy", "Precious Metals", "Industrial Metals"]
MARKETS = {
    "Crude Oil WTI": {
        "code": "067651",
        "group": "Energy",
        "contract": "WTI-Physical (Light Sweet Crude), NYMEX",
    },
    "Crude Oil Brent": {
        "code": "06765T",
        "group": "Energy",
        "contract": "Brent Last Day, NYMEX",
        "start": "2011-03-08",
    },
    "Heating Oil": {
        "code": "022651",
        "group": "Energy",
        "contract": "NY Harbor ULSD, NYMEX",
    },
    "Natural Gas": {
        "code": "023651",
        "group": "Energy",
        "contract": "Henry Hub Natural Gas, NYMEX",
    },
    "Gold": {"code": "088691", "group": "Precious Metals", "contract": "Gold, COMEX"},
    "Silver": {
        "code": "084691",
        "group": "Precious Metals",
        "contract": "Silver, COMEX",
    },
    "Platinum": {
        "code": "076651",
        "group": "Precious Metals",
        "contract": "Platinum, NYMEX",
    },
    "Palladium": {
        "code": "075651",
        "group": "Precious Metals",
        "contract": "Palladium, NYMEX",
    },
    "Copper": {
        "code": "085692",
        "group": "Industrial Metals",
        "contract": "Copper #1, COMEX",
    },
    "Aluminium": {
        "code": "191693",
        "group": "Industrial Metals",
        "contract": "Aluminum MW US Transaction Premium Platts, COMEX",
    },
    "Steel": {
        "code": "192651",
        "group": "Industrial Metals",
        "contract": "Steel-HRC, COMEX (NYMEX until July 2020)",
    },
}

# Contract notes shown on the page (same code, changed specification or venue).
CONTRACT_NOTES = (
    "WTI is the NYMEX Light Sweet Crude contract (CFTC code 067651). Brent is NYMEX "
    "Brent Last Day (06765T), from March 2011. Heating Oil has been NY Harbor ULSD "
    "since November 2013 (No. 2 heating oil before). Steel (hot-rolled coil) moved "
    "from NYMEX to COMEX in July 2020. Both kept their CFTC contract codes."
)

# ---------- source workbook (scripts/ only; git-ignored in data/local/) ----------
# The hand-maintained workbook, an independent cross-check. It matched the
# CFTC Combined report on contracts that differ from MARKETS for two
# markets, so it is validated against its own contracts.
SOURCE_WORKBOOK = "Commitment_of_Traders_Metals_&_Energy-up.xlsx"
WORKBOOK_RAW_SHEET = "Data - Energy & Metals"
WORKBOOK_SUMMARY_SHEET = "Energy & Metals Summary"
WORKBOOK_FIELDS = {
    "Open Interest": "OpenInterest",
    "Manager Longs": "ManagerLongs",
    "Manager Shorts": "ManagerShorts",
}
WORKBOOK_CODES = {market: [spec["code"]] for market, spec in MARKETS.items()} | {
    "Crude Oil WTI": ["067411"],  # ICE Futures Europe WTI
    "Crude Oil Brent": ["06765J", "06765T"],  # Brent Financial / Brent Last Day
}

# ---------- signal ----------
REGION = "Global"
TYPE = "leading"
INDICATOR = "COT managed money net positioning: {market}"
NET_COL = "NetPctOI"  # (longs - shorts) / open interest, in %
GROSS_COL = "GrossPctOI"  # (longs + shorts) / open interest, in %

# CFTC has published twice a week (Monday and Wednesday data) since
# December 2026, after one report a week (Tuesday data) before. Signals use
# one report per Monday-to-Sunday week, the latest, so the windows below
# stay in weeks whatever the cadence.
WEEK_PERIOD = "W-SUN"

# NEW: percentile and z-score vs the trailing 156 weeks (3 years, current
# week included), with at least 104 weeks (2 years) of data in that window.
WINDOW_WEEKS = 156
MIN_WEEKS = 104

# NEW: crowded at or beyond the 90th / 10th percentile of the window
# (mid-rank percentile, so both tails hold the same number of weeks).
CROWDED_LONG_PCTILE = 90.0
CROWDED_SHORT_PCTILE = 10.0

# NEW: a thin market gets no crowded label: managed money's gross position
# (longs + shorts) averages under 10% of open interest over the window.
THIN_GROSS_PCT = 10.0

# NEW: direction = 4-week change in net % OI, flat within ±2.0 pp.
CHANGE_WEEKS = 4
DIRECTION_BAND = 2.0
DIRECTION_LABELS = {"up": "net buying", "down": "net selling", "flat": "flat"}

REGIMES = {
    "long": "crowded long",
    "short": "crowded short",
    "neutral": "neutral",
    "thin": "thin market",
    "short_history": "insufficient history",
}
REGIME_LABELS = list(REGIMES.values())

MARKET_READ = {
    "crowded long": (
        "Managed money is about as net long as it has been in three years: the trade "
        "is crowded, so a disappointment risks forced selling and a sharp fall."
    ),
    "crowded short": (
        "Managed money is about as net short as it has been in three years: a "
        "positive surprise risks a short-covering rally."
    ),
    "neutral": (
        "Positioning is inside its normal three-year range, so it adds little to the "
        "price outlook on its own."
    ),
    "thin market": (
        "Managed money holds a small share of open interest in this contract, so its "
        "net position says little about crowding; no crowded label is given."
    ),
    "insufficient history": (
        "Less than two years of weekly data in the three-year window, so no "
        "percentile or crowded label is given."
    ),
}

# ---------- page text ----------
BROWSER_TITLE = "COT Positioning — Macro Dashboard"
PAGE_TITLE = "COT Positioning: Managed Money in Energy and Metals"
WHY_IT_MATTERS = (
    "The CFTC's Commitments of Traders report shows how hedge funds and other money "
    "managers are positioned in futures markets. Their net position as a share of "
    "open interest shows how one-sided a trade has become. Positioning at a "
    "three-year extreme says little about direction on its own, but it means "
    "fewer buyers (or sellers) are left, so news against the crowd tends to move "
    "prices further."
)
SUMMARY_RECENT_WEEKS = 8
