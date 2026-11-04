# Macro Dashboard

A Streamlit dashboard that reads the US macro regime from the Treasury yield
curve, the ISM Manufacturing and Services PMIs and University of Michigan
consumer sentiment, with every number traced to its source.

**Live app:** https://mo-macro-dashboard.streamlit.app

![Macro Dashboard home page: 10-year yield, 2s10s spread, ISM PMI and the PMI vs 10-year yield chart](docs/screenshot.png)

## What it shows

**Treasury Yields & Curve.** The yield curve is one of the most reliable
leading indicators of the US cycle: the 2s10s spread compresses or inverts as
markets price policy tightening and slower growth, and re-steepens ahead of
easing. The page shows yields and their weekly, monthly, quarterly and yearly
changes for every tenor from 1 month to 30 years, curve snapshots across
dates, any tenor-against-tenor spread over time, and breakeven inflation
(nominal minus TIPS yields).

**ISM Manufacturing PMI.** A diffusion index where 50 separates expansion
from contraction. It leads industrial production and corporate earnings, and
its New Orders and Prices components are watched for turns in growth and
inflation. The page shows the headline and all ten sub-indices since 1948, a
sub-index heatmap, which manufacturing industries are growing or contracting
each month, and a reconstruction of the headline from its weighted
components.

**ISM Services PMI.** The same diffusion-index reading for the services
sector, which accounts for most US output and employment, so it tracks the
consumer-facing economy that manufacturing data can miss. The page shows the
Services PMI (since 2008) and its ten sub-indices (since 1997), including
Business Activity, Prices and Inventory Sentiment, the same heatmap and
industry rankings, and a reconstruction of the headline from its four equally
weighted components.

**Consumer Sentiment (University of Michigan).** Household confidence
leads consumer spending, about two-thirds of US GDP. The page compares the
sentiment index with its own trailing ten-year average, splits it into
Expectations and Current Conditions, and tracks the gap between them, which
shows whether households expect conditions to improve or worsen. Long charts
shade US recessions. UMich asks dashboards that redistribute its data to
request permission first; until that is granted, the data is kept out of the
repository and the public app shows a "licence pending" note instead (the
page works fully on a local copy).

**Home** sets the PMI against the 10-year yield, a cross-check between the
growth signal and the rates market.

### How the signals work

Each indicator produces one reading in a common format (level, change,
z-score, direction, regime and a one-line market read), dated to its last
complete observation.

- **Curve regime.** The four-week change in the 2s10s spread is combined with
  the direction of the overall yield level: *bull steepener* (yields falling,
  front end faster), *bear steepener*, *bull flattener* or *bear flattener*.
  Moves within ±10bp count as range-bound.
- **ISM regime** (Manufacturing and Services). The PMI's level against 50 is
  combined with its momentum
  (the latest three-month average against the prior three months) to give
  *Expansion*, *Slowdown*, *Contraction* or *Recovery*. Momentum within ±1.0
  point is treated as stable, and the prior month's direction carries
  forward, so the regime does not flip on noise. Readings above 55 or below
  45 are flagged as extreme for Manufacturing; the Services index runs higher,
  so its extreme flag is above 60 or below 45. A note appears when the PMI has
  fallen at least 1 point from its three-month high.
- **Consumer sentiment regime.** The index's level against its trailing
  ten-year average is combined with the same three-month momentum to give
  *Upbeat*, *Cooling*, *Depressed* or *Rebounding*. Sentiment is noisier than
  the PMIs, so momentum within ±2.0 points counts as stable. A z-score of ±2
  or more is flagged as extreme, and the market read notes the gap between
  Expectations and Current Conditions when it is unusually wide or narrow
  (±1.5 standard deviations) or when Expectations exceed Current Conditions.
- **Z-score.** Each level is compared with its own trailing ten years, so a
  reading can be judged against its recent history rather than a fixed
  threshold.

## Data sources

| Source | Series | Update frequency | Licence / attribution |
|---|---|---|---|
| U.S. Department of the Treasury | Daily par yield curve rates: nominal 1m–30y, real (TIPS) 5y–30y | Daily (weekly history before 2026) | Public U.S. government data |
| FRED, Federal Reserve Bank of St. Louis | EFFR, effective Fed Funds rate; USREC, NBER-based recession indicator (chart shading) | Daily; monthly | Subject to FRED's terms of use |
| Institute for Supply Management | Manufacturing PMI and 10 sub-indices (1948 on); industries reporting growth or contraction (from April 2026) | Monthly | Source: ISM Manufacturing Report On Business (Institute for Supply Management). 1948–Sep 2026: ISM monthly releases (ismworld.org), with historical data via Investing.com and Quandl. |
| Institute for Supply Management | Services PMI (2008 on) and 10 sub-indices (1997 on); industries reporting growth or contraction (from January 2026) | Monthly | Source: ISM Services Report On Business (Institute for Supply Management). Jul 1997–Jun 2026: ISM monthly releases (ismworld.org), with historical data via Investing.com and Quandl. |
| University of Michigan, Surveys of Consumers | Index of Consumer Sentiment, Index of Consumer Expectations, Index of Current Economic Conditions (1978 on, final readings) | Monthly | Restricted: kept local, not redistributed until UMich grants permission. Surveys of Consumers, Survey Research Center, University of Michigan. Copyright © 1946–2026 The Regents of the University of Michigan. |

Per-file details are in [`data/README.md`](data/README.md).

## How I check the data

- **Treasury yields:** compared cell by cell with Treasury.gov's own yield
  curve files for 1990–2026: 21,874 nominal and 6,555 TIPS values, 0
  mismatches. Rows added since were checked the same way (464 Treasury values,
  and 29 Fed Funds values against FRED), also with 0 mismatches. The checks
  found and fixed three problems in the stored history: TIPS yields missing
  for 2026, a 3-month series that had come from a different rate on 228 weekly
  dates, and one weekly snapshot holding a stale close.
- **ISM Manufacturing:** compared with the cached values in the source
  workbook: 8,286 values across all 11 series and every month since 1948,
  1,716 cells of the workbook's own heat-map summary, and 432 industry
  rankings, with 0 mismatches.
- **ISM Services:** compared the same way: 3,701 values across all 11 series
  and every month since 1997, 1,289 heat-map cells and 648 industry rankings,
  with 0 mismatches. One workbook cell (December 2015 Exports, typed as 0) is
  left blank on purpose.
- **Consumer sentiment:** compared cell by cell with UMich's published
  final readings: 1,758 values (all three series, every month since 1978),
  0 mismatches; the headline also matches FRED's UMCSENT for all 585 months
  FRED carries (FRED runs a month behind). Five cells in the hand-kept source
  workbook held preliminary mid-month readings and were replaced with the
  finals.
- **Calculations:** 280+ automated tests, including known values from the
  official releases, missing-data cases and the signal format.

## Architecture

```
data/yields/, data/ism/,  committed CSVs (one folder per dataset)
data/recessions/
data/local/               restricted data and source workbooks (git-ignored)
        │
        ▼
src/core/                 paths, loaders, shared maths, chart builders, signal schema
src/modules/<indicator>/  config.py (series, thresholds, labels)
                          calculations.py (pure functions: DataFrame in, DataFrame out)
src/modules/ism_common/   ISM logic shared by Manufacturing and Services
        │
        ▼
Home.py, pages/, ui/      Streamlit UI only (ui/ism_page.py draws both ISM pages)
```

Every module's `get_signal()` returns the same record, so the landing page can
combine indicators into one regime scorecard. Thresholds and labels live in
each module's `config.py`, never in the calculations.

## Run it locally

```
git clone https://github.com/Mo-Heidari1/macro-dashboard.git && cd macro-dashboard
pip install -r requirements.txt
python -m streamlit run Home.py
```

The app runs from the committed data; no key is needed to view it. Refreshing
the Treasury data (`python scripts/update_yields.py`) needs a free
[FRED API key](https://fred.stlouisfed.org/docs/api/api_key.html), read from
the `FRED_API_KEY` environment variable or from `.streamlit/secrets.toml`:

```
FRED_API_KEY = "your-key"
```

The Consumer Sentiment page needs a local copy of the UMich data: download
`tbmics.csv` and `tbmiccice.csv` from the
[Surveys of Consumers tables](https://www.sca.isr.umich.edu/tables.html) into
`data/local/` and run `python scripts/extract_umcsi.py --from-umich`. Without
it the page shows the licence note.

Dependencies are pinned for Python 3.12.

## Roadmap

Next modules, in build order: credit spreads (IG and HY option-adjusted
spreads), Fed policy and liquidity (Fed Funds, M2, the Fed's balance sheet),
CPI and PPI, the trade-weighted dollar, building permits, euro-area benchmark yields, the EU Economic Sentiment
Indicator, CFTC positioning, China PMIs, NFIB small-business optimism and a
commodities basket. Once five or more modules report signals, the landing
page will combine them into a single regime scorecard.

## Licence

The code is released under the [MIT License](LICENSE). The data belongs to
its sources (the U.S. Department of the Treasury, the Federal Reserve Bank of
St. Louis, the Institute for Supply Management and the University of
Michigan) and remains subject to their terms; see the attribution above.

---

**GitHub description:** Macro regime dashboard: US Treasury yield curve and
ISM Manufacturing PMI signals, validated against their sources (Streamlit).

**Topics:** `macroeconomics` `streamlit` `quantitative-finance` `python` `fred-api`
