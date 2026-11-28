# Data sources

Only free, public sources are used (ADR 0001). Raw files stay local (`data/raw/`, git-ignored).
Restricted sources are described here but their values are never copied into committed files.
Quality results quoted below come from `reports/quality.json` (run on 2026-11-28).

| Source | Used for | Resolution | Access | Licence / terms | Status |
|---|---|---|---|---|---|
| ENTSO-E Transparency Platform | Day-ahead prices, actual load, actual generation | 60 min, 15 min from 2025-10-01 | REST API, personal token | Attribution "ENTSO-E Transparency Platform"; exact terms to be verified | Used |
| World Bank Pink Sheet | Monthly TTF-based gas price | Monthly | XLSX download | CC BY 4.0 (to be confirmed) | Used |
| ECB Data Portal | USD/EUR reference rate | Daily | API, no key | Reuse with source attribution | Used |
| EEX EUA auctions | Carbon price proxy | Auction days | XLSX download | No systematic republication; derived values only | Used, restricted |
| EEX Neutral Gas Price TTF | Daily TTF price | Daily, last 60 days per download | CSV download | No systematic republication; derived values only | Used, restricted |
| ICE Endex TTF | TTF futures settlements | Daily | Not available free | Redistribution needs consent | Not used (ADR 0004) |
| GME | Italian national price | Hourly | Not used | Personal-use licence; reservation on automated analysis | Not used (ADR 0001) |

## ENTSO-E Transparency Platform

- **What we use:** day-ahead prices (14 areas: seven Italian zones and ES, FR, DE_LU, AT, CH, SI,
  GR), actual total load (Italy, its seven zones, ES) and actual generation per production type
  (same areas as load).
- **URL:** https://transparency.entsoe.eu (API: https://web-api.tp.entsoe.eu).
- **Resolution and history:** from 2024-01-01 to the latest published interval. Prices are hourly
  and switch to 15 minutes on 2025-10-01 for most areas; CH switches on 2026-11-04. Italian load
  switches to 15 minutes on 2024-12-31.
- **Access:** `entsoe-py` client, one request per area, dataset and month; token in `.env`
  (`ENTSOE_API_KEY`), never committed.
- **Licence and compliance:** the platform asks users to credit "ENTSO-E Transparency
  Platform". The exact reuse terms have **not yet been verified** and must be checked before
  the data is shared outside the private repository. Attribution is shown in the README and
  will be shown in the dashboard.
- **Current day and tomorrow:** the current day is partial (load and generation stop at the
  last published interval), and tomorrow's day-ahead prices appear from about 13:00 CET. Both
  are normal. They show up in the quality report as missing intervals for the last day
  (see below) and as a day-ahead end date one day ahead of "today".

### Known data issues

Figures below are from the run of 2026-11-28. Fetch result: 1,120 monthly files, 0 failures,
0 "no data" entries. Quality report of that run (after the generation completeness fix):
191 pass, 21 warn, 0 fail. After the IT_SUD 2024-05 re-fetch and the new `main_type_coverage`
check (later run of 2026-11-28, which also re-fetched the current and previous months): 200 pass,
21 warn, 0 fail.
Non-pass results and decisions:

| Result | Cause | Decision |
|---|---|---|
| Prices FR, DE_LU, GR: 96 intervals missing on 2026-11-21 (0.17 %) | ENTSO-E has no day-ahead prices for that day for these areas | Real gap in the source; kept as a warning. Re-fetched on every run, so it will be filled if ENTSO-E publishes it later. |
| Load, all Italian areas: 41 intervals missing (0.05 %): 38 on 2026-11-28 and 3 on 2024-12-31 | The 2026-11-28 gap is the partial current day; the 3 intervals on 2024-12-31 are the day the series switches to 15-minute values (cause not investigated further) | Expected; warning only. |
| Load ES: 186 intervals missing (0.18 %), mostly 2025-04-28/29 and the partial current day | 28 April 2025 is the Iberian blackout; data were not published | Real event; warning only. |
| Generation, every area: `completeness` is `warn` (0.12 % of intervals missing in every Italian area, 94 of 75,768; 0.18 % for ES) | Italy: 53 intervals on 2026-11-19 (still missing after the re-fetch of November) and the partial current day (38 intervals on 2026-11-28); ES: mostly 2025-04-28/29 (Iberian blackout) | Warning only. |

**Generation completeness.** ENTSO-E does not publish a value for every production type in
every interval: types are omitted when they did not operate or were not reported (for example
pumped-storage generation and consumption, geothermal, energy storage, which only appears from
2025-01-01, and consumption series for coal, oil, solar and wind, which exist for a few weeks
only). Completeness is therefore measured at area level: an interval counts as present when at
least one production type reports. Per-series reporting shares are given as information
(`type_coverage`; in the run of 2026-11-28 the 24 series of Italy range from 0.0 % for some
consumption series to full coverage), and `categories_present` warns if Solar or Fossil Gas
have no rows. `main_type_coverage` warns, per local month, when Solar, Fossil Gas or Wind
Onshore (each one only where the area reports it in at least half of its months) is absent or
covers less than 95 % of the month's area timestamps; solar is measured over local hours
10–15 only, because some areas (IT_SARD) omit zero-valued night-time points. IT_SARD / Fossil
Gas is exempt (Sardinia has almost no gas-fired plants; `config.MAIN_TYPE_EXEMPTIONS`). The
check was added after the IT_SUD file for 2024-05 was found to hold Biomass only (720 rows; an incomplete
ENTSO-E response, cause unknown): the file was deleted and re-fetched on 2026-11-28 and now holds the usual
12 production types; a scan of every raw generation file found no other month with far fewer
types than its area's median. At area level 0.12 % of intervals are missing in the Italian areas and 0.18 % in ES
(see the table above). Analyses must not treat a missing
generation row as zero without checking the type.

**Other facts relevant to users**

- Resolution check: prices show a single switch to 15 minutes on 2025-10-01 (CH on 2026-11-04).
  Generation resolution is now checked per series (a bug reported 0 minutes before; fixed).
- Zonal load sum: the sum of the seven zones equals the Italian national load (median gap 0.00 %).
- The raw ENTSO-E generation response can mix tuple and plain column labels in one month
  (found for IT_SUD and IT_SICI, December 2024); the connector now normalises them.

## World Bank Pink Sheet

- **What we use:** "Natural gas, Europe" monthly price (TTF-based) in USD/MMBtu.
- **URL:** https://www.worldbank.org/en/research/commodity-markets (file `CMO-Historical-Data-Monthly.xlsx`).
- **Resolution and history:** monthly, long history; we keep 2024 onwards for the pipeline.
- **Access:** direct XLSX download, no key. The download URL contains a document id that changes
  when the Pink Sheet is republished; the connector fails loudly if the file is not an XLSX.
- **Licence and compliance:** published under CC BY 4.0 (**to be confirmed**). Attribution:
  "World Bank Commodity Price Data (The Pink Sheet)".
- **Known data issues:** none found. It is a monthly average, so every day of a month gets the
  same price; see ADR 0002 and the data dictionary.

## ECB Data Portal

- **What we use:** daily USD/EUR euro foreign exchange reference rate (series
  `EXR.D.USD.EUR.SP00.A`), averaged by month to convert the World Bank price.
- **URL:** https://data.ecb.europa.eu
- **Resolution and history:** one value per TARGET working day, from 1999; not published on
  weekends and holidays.
- **Access:** SDMX REST API, CSV format, no key.
- **Licence and compliance:** reuse is allowed with source attribution ("Source: ECB").
- **Known data issues:** none. Missing weekend values are expected; the monthly mean ignores them.

## EEX EUA primary auctions (restricted)

- **What we use:** clearing price of EU Allowance primary-market auctions, as a carbon price
  proxy. The description of the product is in the data dictionary; **no price is reproduced in
  this repository.**
- **URL:** https://www.eex.com (auction report files).
- **Resolution and history:** auction days only (current-year file plus the 2012 to 2025 archive).
- **Access:** XLSX per year and a ZIP archive, no key.
- **Licence and compliance:** EEX does not allow systematic republication of its data. The
  values are kept in `data/raw/` and `data/interim/` (git-ignored). Only derived values (the gas
  power cost) may be published. Raw series are not shown in the dashboard or CSV downloads.
- **Known data issues:** none found. On non-auction days the last price is carried forward
  (`carbon_source = eex_auction_carried_forward`). Auction prices differ slightly from the
  futures prices that other analyses use.

### Why only monthly gas-cost aggregates are published

The gas power cost of a day is a fixed formula of that day's gas and carbon prices
(`gas / 0.5 + 0.37 × EUA + 2`). Published per day, or per interval as the cost or the gap
`price − cost` next to the price, it would let a reader recover restricted EEX values exactly:
on days where the gas price is the public World Bank monthly value, the EUA auction price
follows by inverting the formula, and from 2026-09-28 the EEX NGP daily price follows in the same
way. The committed metric tables therefore contain only the monthly mean of the gas power cost
(`gas_cost_monthly`), monthly quantiles of the gap per area (`gas_gap_monthly`) and the
`influenced` flag per interval. The daily values remain available locally in `data/interim/`
(git-ignored) for analysis. A monthly mean still implies, for months priced with the World Bank
gas value, the month's average carbon price over all days (auction prices carried forward
between auctions); no individual auction or NGP price can be recovered from it.

## EEX Neutral Gas Price TTF (restricted)

- **What we use:** daily TTF index for a delivery day. **No price is reproduced here.**
- **URL:** https://www.eex.com (file `TTF_NGP_60_Days.csv` on gasandregistry.eex.com).
- **Resolution and history:** daily, but the free file covers only the last 60 days. Every
  `fetch` archives the download and appends to a local history, so collection (from late
  September 2026) is continuous from the first download.
- **Access:** CSV download, no key.
- **Licence and compliance:** as for the EEX auctions: derived values only.
- **Known data issues:** the daily history is short (about two months), so the cross-source
  check against the World Bank monthly price can only be evaluated for complete months. Only
  October 2026 qualifies so far (at least 15 days of NGP data), and it agrees within the 10 %
  tolerance. More months are checked as the history grows.

## ICE Endex TTF (not used)

Checked on 2026-11-28 with public pages only: no free price history was found and end-of-day
data is sold by subscription. See ADR 0004. No connector exists.

## GME (not used)

The Italian market operator's data are excluded: the licence allows personal use only and
reserves restrictions on automated analysis (ADR 0001). The Italian national price is the
load-weighted average of the ENTSO-E zonal prices and is never called by the GME index name.
