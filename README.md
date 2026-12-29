# Macro Dashboard

A Streamlit dashboard that reads the US macro regime from the Treasury yield
curve, the ISM Manufacturing and Services PMIs and University of Michigan
consumer sentiment, and tracks speculative positioning in energy and metals
futures, with every number traced to its source.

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
shade US recessions. The data (final monthly readings since 1978) is
published with permission from the University of Michigan. Source: University of Michigan, Surveys of Consumers.

**COT Positioning (CFTC Commitments of Traders).** How hedge funds and
other money managers are positioned in 11 energy and metals futures markets
(NYMEX WTI and Brent Last Day, heating oil, natural gas, gold, silver,
platinum, palladium, copper, aluminium and steel). Their net position as a
share of open interest shows how crowded a trade is: at a three-year extreme,
news against the crowd tends to move prices further. The page ranks every
market against its own trailing three years and charts each one with its
10th and 90th percentile bands. Positioning is a market measure, not a macro
regime, so it will not feed the planned regime scorecard. Source: U.S. Commodity Futures Trading Commission (CFTC), Commitments of Traders, Disaggregated Futures-and-Options Combined reports (managed money positions), weekly.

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
- **COT positioning.** Net % of open interest (managed-money longs minus
  shorts) is ranked against its trailing 156 weeks: at or beyond the 90th
  percentile is *crowded long*, at or below the 10th *crowded short*,
  otherwise *neutral*. A market needs 104 weeks of data in that window, and
  one where managed money averages under 10% of open interest is marked
  *thin* and gets no crowded label. Direction is the four-week change (±2
  percentage points counts as flat). CFTC has reported twice a week since
  December 2026; the signal uses the latest report in each week.
- **Z-score.** Each level is compared with its own trailing ten years (three
  years for COT positioning), so a reading can be judged against its recent
  history rather than a fixed threshold.

## Data sources

| Source | Series | Update frequency | Licence / attribution |
|---|---|---|---|
| U.S. Department of the Treasury | Daily par yield curve rates: nominal 1m–30y, real (TIPS) 5y–30y | Daily (weekly history before 2026) | Public U.S. government data |
| FRED, Federal Reserve Bank of St. Louis | EFFR, effective Fed Funds rate; USREC, NBER-based recession indicator (chart shading) | Daily; monthly | Subject to FRED's terms of use |
| Institute for Supply Management | Manufacturing PMI and 10 sub-indices (1948 on); industries reporting growth or contraction (from April 2026) | Monthly | Source: ISM Manufacturing Report On Business (Institute for Supply Management). 1948–Nov 2026: ISM monthly releases (ismworld.org), with historical data via Investing.com and Quandl. |
| Institute for Supply Management | Services PMI (2008 on) and 10 sub-indices (1997 on); industries reporting growth or contraction (from January 2026) | Monthly | Source: ISM Services Report On Business (Institute for Supply Management). Jul 1997–Nov 2026: ISM monthly releases (ismworld.org), with historical data via Investing.com and Quandl. |
| University of Michigan, Surveys of Consumers | Index of Consumer Sentiment, Index of Consumer Expectations, Index of Current Economic Conditions (1978 on, final readings) | Monthly | Published with permission from the University of Michigan. Source: University of Michigan, Surveys of Consumers. |
| U.S. Commodity Futures Trading Commission | Commitments of Traders, Disaggregated Futures-and-Options Combined: open interest and managed-money longs and shorts, 11 energy and metals contracts (2006 on) | Weekly (twice weekly since December 2026) | Public domain. Source: U.S. Commodity Futures Trading Commission (CFTC), Commitments of Traders, Disaggregated Futures-and-Options Combined reports (managed money positions), weekly. |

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
  final readings: 1,764 values (all three series, every month from January
  1978 to December 2026), 0 mismatches; the headline also matches FRED's
  UMCSENT for all 587 months FRED carries (FRED runs a month behind). Five
  cells in the hand-kept source workbook held preliminary mid-month readings
  and were replaced with the finals.
- **COT positioning:** built from CFTC's own annual report files by fixed
  contract code, and compared with them both ways: 32,070 values (10,690
  market-reports, 2006 to December 2026), 0 mismatches; the same 32,070
  values match CFTC's public reporting API. A hand-kept workbook was checked
  separately against the contracts it used: 31,230 values, 0 mismatches, and
  every one of its 10,410 market-weeks matched exactly one CFTC contract on
  open interest, longs and shorts together. That check found that its
  "WTI" was the ICE contract and that its Brent switched between two NYMEX
  Brent contracts in 2011–2013; the stored history uses NYMEX WTI and Brent
  Last Day throughout. Net % OI recomputed in code matches all 10,410 of the
  workbook's formula values and the 275 on its summary sheet.
- **Calculations:** 280+ automated tests, including known values from the
  official releases, missing-data cases and the signal format.

## Architecture

```
data/yields/, data/ism/,  committed CSVs (one folder per dataset)
data/recessions/,
data/umcsi/, data/cot/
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

To add new UMCSI months, download `tbmics.csv` and `tbmiccice.csv` from the
[Surveys of Consumers tables](https://www.sca.isr.umich.edu/tables.html) into
`data/local/`, run
`python scripts/extract_umcsi.py --from-umich --months YYYY-MM`, then
`python scripts/validate_umcsi.py`.

To refresh the COT positioning history, run `python scripts/update_cot.py`
(no key needed). It downloads CFTC's current annual report file, appends new
reports, lists any value CFTC has revised, and runs
`python scripts/validate_cot.py`.

Dependencies are pinned for Python 3.12.

## Roadmap

Next modules, in build order: credit spreads (IG and HY option-adjusted
spreads), Fed policy and liquidity (Fed Funds, M2, the Fed's balance sheet),
CPI and PPI, the trade-weighted dollar, building permits, euro-area benchmark yields, the EU Economic Sentiment
Indicator, China PMIs, NFIB small-business optimism and a
commodities basket. Once five or more modules report signals, the landing
page will combine them into a single regime scorecard.

## Licence

The code is released under the [MIT License](LICENSE). The data belongs to
its sources (the U.S. Department of the Treasury, the Federal Reserve Bank of
St. Louis, the Institute for Supply Management, the University of Michigan
and the U.S. Commodity Futures Trading Commission) and remains subject to
their terms; see the attribution above.

---

**GitHub description:** Macro regime dashboard: US Treasury yield curve and
ISM Manufacturing PMI signals, validated against their sources (Streamlit).

**Topics:** `macroeconomics` `streamlit` `quantitative-finance` `python` `fred-api`
