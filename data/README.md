# Data

One folder per dataset. All stored data is CSV.

| Folder | Contents | In git |
|---|---|---|
| `data/yields/` | Treasury yields history (public data, full history) | Committed |
| `data/ism/` | ISM Manufacturing and ISM Services history and sector rankings (with attribution) | Committed |
| `data/recessions/` | US recession months for chart shading (public data) | Committed |
| `data/umcsi/` | UMich consumer sentiment history (published with permission) | Committed |
| `data/local/` | Source workbooks and downloaded source tables (ISM workbooks, UMich tables); also an optional local override of `yields_history.csv` | Git-ignored, never committed |

ISM data is read only from `data/ism/` and UMCSI data only from
`data/umcsi/`. The Treasury loader uses
`data/local/yields_history.csv` if it exists, otherwise `data/yields/`
(`src/core/paths.py`; each module's `config.py` sets `DATA_FOLDER`).
Workbooks and ISM industry comment text are never committed.

| File | Folder | Source | Licence | Frequency | Notes |
|---|---|---|---|---|---|
| `yields_history.csv` | `yields/` (committed, full history) | U.S. Department of the Treasury, daily par yield curve rates (nominal and real); FRED series EFFR (effective Fed Funds rate) | Public | Weekly (Sunday-dated, carrying the prior Friday's close) to 2025; daily from 2026-01-01 | Refreshed with `scripts/update_yields.py`. Validated cell by cell against Treasury.gov for 1990–2026 (rows added through 2026-10-26 also checked against FRED for Fed Funds; rows from 2026-10-27 to 2026-12-28 checked against FRED DFII10 for the 10yr real yield and T10Y2Y for 2s10s) with `scripts/validate_yields.py` (nominal and TIPS; Fed Funds not covered). Corrected from Treasury.gov: 2026 weekday TIPS (were missing), the 3mo column on Sunday rows 2021-12-26 to 2026-06-28 (held a lower, T-bill-style rate), and the stale 2021-01-03 row. |
| `ism_history.csv` | `ism/` (committed) | headline PMI and 10 sub-indices. Source: ISM Manufacturing Report On Business (Institute for Supply Management). 1948–Nov 2026: ISM monthly releases (ismworld.org), with historical data via Investing.com and Quandl. | Committed with attribution (licence code A) | Monthly, 1948 to Nov 2026 (sub-index start dates vary) | Updated by hand each month with `scripts/update_ism.py` or the page form, or imported from the local workbook with `scripts/extract_ism.py --months`. Validated against the workbook's cached values with `scripts/validate_ism.py` (all months, all 11 series). |
| `ism_sectors.csv` | `ism/` (committed) | industries reporting growth/contraction, ranked. Source: ISM Manufacturing Report On Business (Institute for Supply Management). 1948–Nov 2026: ISM monthly releases (ismworld.org), with historical data via Investing.com and Quandl. | Committed with attribution (licence code A) | Monthly, Apr 2026 to Nov 2026 (all 7 categories) | Long format: Category, Date, Industry, Direction, Score (rank within growth/contraction; 0 = neutral). Only rows from `SECTORS_START` (2026-04) are committed. Industry comment text is never committed. |
| `ISM_Manufacturing_Index_Updated2.xlsx` | `local/` (git-ignored) | Source workbook for the ISM CSVs (through Sep 2026; replaces `ISM_Manufacturing_Index_Updated.xlsx`) | Never committed | — | Workbooks and industry comment text stay local. The old local `ism_history.csv` / `ism_sectors.csv` copies here are no longer read. |
| `ISM Manufacturing Update Oct-Nov 2026.xlsx` | `local/` (git-ignored) | Partial update workbook: Oct–Nov 2026 only (series and Sectors), imported with `scripts/extract_ism.py --months` | Never committed | — | Holds industry comments that stay local; the scripts open it read-only, so comments are never read. |
| `ism_services_history.csv` | `ism/` (committed) | Services PMI (the workbook's "NMI") and 10 sub-indices. Source: ISM Services Report On Business (Institute for Supply Management). Jul 1997–Nov 2026: ISM monthly releases (ismworld.org), with historical data via Investing.com and Quandl. | Committed with attribution (licence code A) | Monthly: Services PMI from Jan 2008 (ISM's Business Activity index was the headline before), sub-indices from Jul 1997; to Nov 2026 | Imported from the local workbook with `scripts/extract_ism.py --module services` (new months with `--months`) or typed in with `scripts/update_ism.py --module services`. Validated with `scripts/validate_ism.py --module services`. **December 2015 Exports is blank on purpose**: the workbook has it typed as 0, which is impossible for a diffusion index (config `BLANKED_CELLS`). |
| `ism_services_sectors.csv` | `ism/` (committed) | industries reporting growth/contraction, ranked. Source: ISM Services Report On Business (Institute for Supply Management). Jul 1997–Nov 2026: ISM monthly releases (ismworld.org), with historical data via Investing.com and Quandl. | Committed with attribution (licence code A) | Monthly, Jan 2026 to Nov 2026 (6 categories) | Same format as the Manufacturing file. Only rows from `SECTORS_START` (2026-01) are committed. Industry comment text is never committed. |
| `ISM_NonManufacturing_Index - updated.xlsx` | `local/` (git-ignored) | Source workbook for the ISM Services CSVs (through Jun 2026) | Never committed | — | Holds industry comments (Sep–Dec 2020) that stay local. |
| `ISM_Services_Jul-Nov-2026_extract.xlsx` | `local/` (git-ignored) | Partial update workbook: Jul–Nov 2026 only (series and Sectors), imported with `scripts/extract_ism.py --module services --months` | Never committed | — | Opened read-only by the scripts. |
| `usrec.csv` | `recessions/` (committed, full history) | FRED series USREC (Federal Reserve Bank of St. Louis): NBER-based recession indicator, 1 = recession month | Public | Monthly, Dec 1854 onward | Used only to shade recessions on long US charts. Refreshed with `scripts/update_recessions.py`, which replaces the file (NBER dates turning points after the fact) and prints every changed month. Checked against the NBER chronology for the 2008–09 and 2020 recessions in `tests/test_recessions.py`. |
| `umcsi_history.csv` | `umcsi/` (committed) | Sentiment, Expectations and Current Conditions (UMich Index of Consumer Sentiment, Index of Consumer Expectations, Index of Current Economic Conditions). Source: University of Michigan, Surveys of Consumers. | Published with permission from the University of Michigan (licence code P) | Monthly, Jan 1978 to Dec 2026, final readings only | Built from UMich's tables with `scripts/extract_umcsi.py --from-umich` (new months with `--months`) or typed in with `scripts/update_umcsi.py --final`. Validated cell by cell with `scripts/validate_umcsi.py` against UMich's tables (all three series) and FRED UMCSENT (headline). Five workbook cells that held preliminary readings (positions in config `PRELIMINARY_CELLS`) are replaced by UMich's finals. |
| `tbmics.csv`, `tbmiccice.csv` | `local/` (git-ignored) | UMich's monthly tables (headline; Current Conditions ICC and Expectations ICE), downloaded from sca.isr.umich.edu/tables.html | Source files, never committed | Monthly | Source and cross-check for `umcsi_history.csv`. |
| `my-UMCSI.xlsx` | `local/` (git-ignored) | Hand-kept workbook, sheet UMCSI-Exp-CC (Jan 1978 to Jun 2026) | Never committed | — | Original source of the history; cross-checked by `scripts/validate_umcsi.py`. |

UMich consumer sentiment data is published with permission from the
University of Michigan (December 2026). Only UMich's final monthly readings
are stored; the downloaded tables and the hand-kept workbook stay in
`data/local/`.
