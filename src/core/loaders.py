"""
Shared data loaders: CSV readers (with an optional data/local/ override), and
network fetchers for public sources.

Fetchers here are plain functions with no Streamlit dependency (engineering
rule 3). Pages wrap them in st.cache_data and handle the fall-back-to-CSV
warning themselves (rule 6).

Sources:
- Treasury.gov daily par yield curves (nominal and real/TIPS):
    https://home.treasury.gov/resource-center/data-chart-center/interest-rates/
- FRED (St. Louis Fed) series observations API; needs a free key:
    https://fred.stlouisfed.org/docs/api/api_key.html
- CFTC Commitments of Traders: the annual "Historical Compressed" report
  files, and the public reporting API (no key):
    https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/
    https://publicreporting.cftc.gov/
"""

import io
import os
import zipfile

import pandas as pd
import requests

from src.core.paths import dataset_dir, resolve_data_file

TREASURY_NOMINAL_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&"
    "field_tdr_date_value={year}&page&_format=csv"
)
TREASURY_TIPS_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all?type=daily_treasury_real_yield_curve&"
    "field_tdr_date_value={year}&page&_format=csv"
)
FRED_URL = "https://api.stlouisfed.org/fred/series/observations"


# ---------- stored CSVs ----------


def read_dated_csv(path: str, date_col: str = "Date") -> pd.DataFrame:
    """Read a CSV with `date_col` parsed as datetime."""
    return pd.read_csv(path, parse_dates=[date_col])


def load_dataset(filename: str, folder: str) -> tuple[pd.DataFrame, bool]:
    """
    Load `filename` from data/local/ if present, otherwise from the dataset's
    committed folder data/<folder>/. Returns (df, is_committed).
    """
    path, is_committed = resolve_data_file(filename, dataset_dir(folder))
    return read_dated_csv(path), is_committed


# ---------- Treasury.gov ----------


def parse_treasury_curve(raw: pd.DataFrame, col_map: dict) -> pd.DataFrame:
    """
    Keep Date plus the columns in `col_map`, renamed by it. Headers are
    matched ignoring case and surrounding spaces: Treasury labels nominal
    tenors "10 Yr" but real (TIPS) tenors "10 YR".
    """
    wanted = {k.strip().upper(): v for k, v in col_map.items()}
    rename = {"Date": "Date"}
    for col in raw.columns:
        key = str(col).strip().upper()
        if key in wanted:
            rename[col] = wanted[key]
    out = raw[list(rename)].rename(columns=rename)
    out["Date"] = pd.to_datetime(out["Date"])
    return out


def fetch_treasury_curve(
    year: int, col_map: dict, real: bool = False, timeout: int = 60
) -> pd.DataFrame:
    """
    Daily par yield curve for `year` from Treasury.gov (nominal, or real/TIPS
    if `real`), keeping Date plus the columns in `col_map`, renamed by it.
    """
    url = (TREASURY_TIPS_URL if real else TREASURY_NOMINAL_URL).format(year=year)
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return parse_treasury_curve(pd.read_csv(io.StringIO(resp.text)), col_map)


# ---------- FRED ----------


def fetch_fred_series(
    series_id: str, api_key: str, start_date: str, value_name: str | None = None
) -> pd.DataFrame:
    """FRED series observations from start_date to today, as Date + one value column."""
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": start_date,
    }
    resp = requests.get(FRED_URL, params=params, timeout=30)
    resp.raise_for_status()
    obs = resp.json()["observations"]
    df = pd.DataFrame(obs)[["date", "value"]]
    name = value_name or series_id
    df["Date"] = pd.to_datetime(df["date"])
    df[name] = pd.to_numeric(df["value"], errors="coerce")
    return df[["Date", name]]


# ---------- CFTC Commitments of Traders ----------


def parse_cftc_report(
    raw: pd.DataFrame,
    fields: dict,
    codes: list[str] | None = None,
    text_cols: tuple[str, ...] = ("Code",),
) -> pd.DataFrame:
    """
    CFTC report rows (annual-file or API columns, matched ignoring case,
    surrounding spaces and - versus _, which the API uses instead) as the columns named by `fields` (source -> output).
    "Date" is parsed as a date; `text_cols` stay stripped text (contract
    codes can start with 0); every other column becomes a number. With
    `codes`, only those contracts are kept.
    """

    def key(name) -> str:
        return str(name).strip().lower().replace("-", "_")

    wanted = {key(k): v for k, v in fields.items()}
    rename = {c: wanted[key(c)] for c in raw.columns if key(c) in wanted}
    missing = set(wanted.values()) - set(rename.values())
    if missing:
        raise ValueError(f"CFTC report is missing columns: {sorted(missing)}")
    out = raw[list(rename)].rename(columns=rename).copy()
    for col in out.columns:
        values = out[col].astype(str).str.strip()
        if col == "Date":
            out[col] = pd.to_datetime(values.str[:10])
        elif col in text_cols:
            out[col] = values
        else:
            out[col] = pd.to_numeric(values, errors="coerce")
    if codes is not None:
        out = out[out["Code"].isin(codes)]
    return out.reset_index(drop=True)


def read_cftc_zip(content: bytes) -> pd.DataFrame:
    """The one text table inside a CFTC annual report zip, every column as text."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        (name,) = z.namelist()
        with z.open(name) as f:
            return pd.read_csv(f, dtype=str, low_memory=False)


def fetch_bytes(url: str, timeout: int = 120) -> bytes:
    """GET `url` and return the body; raises on an HTTP error."""
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.content


def cached_download(url: str, path: str, refresh: bool = False) -> bytes:
    """
    The file at `url`, read from `path` if it is already saved there (unless
    `refresh`), otherwise downloaded and saved to `path` first.
    """
    if os.path.exists(path) and not refresh:
        with open(path, "rb") as f:
            return f.read()
    content = fetch_bytes(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)
    return content


def fetch_cftc_api(
    url: str, codes: list[str], since: str | None = None, page_size: int = 50_000
) -> pd.DataFrame:
    """
    Every row for `codes` from a CFTC public reporting (Socrata) dataset,
    optionally only reports dated after `since` (YYYY-MM-DD), paging until
    a short page. Columns are the API's, as text.
    """
    where = "cftc_contract_market_code in ({})".format(
        ", ".join(f"'{c}'" for c in codes)
    )
    if since:
        where += f" and report_date_as_yyyy_mm_dd > '{since}T00:00:00.000'"
    pages, offset = [], 0
    while True:
        params = {
            "$where": where,
            "$order": "report_date_as_yyyy_mm_dd, cftc_contract_market_code",
            "$limit": page_size,
            "$offset": offset,
        }
        resp = requests.get(url, params=params, timeout=120)
        resp.raise_for_status()
        rows = resp.json()
        pages.append(pd.DataFrame(rows, dtype=str))
        if len(rows) < page_size:
            break
        offset += page_size
    return pd.concat(pages, ignore_index=True)
