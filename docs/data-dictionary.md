# Data dictionary

All timestamps are timezone-aware **UTC** instants. Local-time logic (Europe/Rome) is applied
when querying; "date" columns are plain calendar dates. Processed tables are committed
(`data/processed/<table>/<year>.parquet`, one file per UTC year). Interim tables contain values
from restricted sources and are **never committed** (`data/interim/`, git-ignored).

Areas use `entsoe-py` codes: Italian bidding zones `IT_NORD`, `IT_CNOR`, `IT_CSUD`, `IT_SUD`,
`IT_CALA`, `IT_SICI`, `IT_SARD`; `IT` for Italy as a whole; neighbours `ES`, `FR`, `DE_LU`, `AT`,
`CH`, `SI`, `GR`.

## Processed tables (committed)

### `prices` — day-ahead electricity prices

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | Bidding zone or country (7 Italian zones + 7 neighbours). |
| `timestamp` | datetime64, UTC | | Start of the delivery interval. |
| `resolution_minutes` | int | minutes | Interval length of that area and local day: 60, or 15 from the switch to 15-minute market time units (2025-10-01). Mode of the spacing per area and local day; 60 if it cannot be inferred. |
| `price_eur_mwh` | float | EUR/MWh | Day-ahead clearing price of the interval, as published by ENTSO-E. Negative values are valid. |

Partitions are by UTC year, so the first local hour of 2024 (23:00 UTC on 2023-12-31) sits in a
tiny `2023.parquet` file.

Prices for the day after "today" appear as soon as the day-ahead auction results are published
(about 13:00 CET); the current day is therefore complete and the next day may be present.

### `load` — actual total load

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | `IT`, the seven Italian zones, or `ES`. |
| `timestamp` | datetime64, UTC | | Start of the interval. |
| `resolution_minutes` | int | minutes | As above. |
| `load_mw` | float | MW | Actual total load (average power over the interval). The current day is partial: data stops at the last published interval. |

### `generation` — actual generation per production type

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | `IT`, the seven Italian zones, or `ES`. |
| `timestamp` | datetime64, UTC | | Start of the interval. |
| `resolution_minutes` | int | minutes | As above. |
| `psr_type` | string | | ENTSO-E production type label (e.g. `Fossil Gas`, `Solar`, `Wind Onshore`, `Hydro Water Reservoir`, `Hydro Pumped Storage`). The set of types differs by area and is listed in the quality report only where relevant. |
| `direction` | string | | `generation`, or `consumption` (for types that also report consumption, such as pumped storage). |
| `mw` | float | MW | Average power over the interval. |

A missing row means the type did not report in that interval; do not read it as zero without checking the area's coverage (see data-sources.md).

## Interim tables (not committed)

### `gas_daily` — daily TTF gas price (restricted values)

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `date` | datetime64 | | Calendar day, from 2024-01-01 to the build day. |
| `ttf_eur_mwh` | float | EUR/MWh | TTF price used for that day (see priority below). Empty where no source covers the day. |
| `gas_source` | string | | `eex_ngp` (EEX Neutral Gas Price for that delivery day), `worldbank_monthly` (monthly average of the month containing the day), or `missing`. |

### `carbon_daily` — daily EUA price (restricted values)

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `date` | datetime64 | | Calendar day. |
| `eua_eur_t` | float | EUR/tCO2 | EUA primary auction clearing price, carried forward on days without an auction (mean if several auctions on one day). |
| `carbon_source` | string | | `eex_auction` (auction held that day) or `eex_auction_carried_forward`. |

## Raw tables (local only)

| Dataset | File | Columns |
|---|---|---|
| ENTSO-E prices, load | `data/raw/entsoe/<dataset>/<area>/<YYYY-MM>.parquet` | `timestamp` (UTC), `value` (float), `area` |
| ENTSO-E generation | `data/raw/entsoe/generation/<area>/<YYYY-MM>.parquet` | `timestamp` (UTC), `psr_type`, `direction`, `value` (MW), `area` |
| World Bank | `data/raw/worldbank/natural_gas_europe.parquet` | `month` (first day), `usd_per_mmbtu` |
| ECB | `data/raw/ecb/usd_eur.parquet` | `date`, `usd_per_eur` |
| EEX auctions | `data/raw/eex_auctions/auctions.parquet` | `date`, `auction`, `price_eur_t` |
| EEX NGP | `data/raw/eex_ngp/ttf_ngp_history.parquet` | `date`, `ttf_eur_mwh`, `volume_mwh`, `trades` |

## Product notes: which price is which

Gas and carbon prices come from different products than the ones used in some published
analyses. Differences are expected and are stated in the methodology.

- **TTF day-ahead vs front-month.** EEX NGP is an index for a **delivery day** (a day-ahead type
  price). Front-month TTF is a futures price for the next delivery month. Analyses that use
  front-month futures (Ember does) will differ, mostly in the level and in how fast the price
  reacts to news.
- **EEX NGP.** Daily index value for a delivery day, from trades on that day. The free file covers
  the last 60 days only; the daily history is therefore built by archiving every download. It is
  a restricted source: values stay local.
- **World Bank.** Monthly average of "Natural gas, Europe" (TTF-based), in USD/MMBtu. Converted
  to EUR/MWh with `1 MMBtu = 0.293071 MWh` and the monthly mean of the ECB daily USD/EUR
  reference rate. Every day of a month gets the same value.
- **EUA primary auction vs EUA futures.** The carbon price is the clearing price of EEX primary
  market auctions (auction days only, carried forward in between). Ember uses front-December
  futures. The auction price is usually close but not identical; expect small differences in the
  gas power cost.
- **Gas power cost.** Built from the above in Plan 2 (`gas_price / 0.5 + 0.37 x carbon_price + 2`);
  only the derived cost, not its restricted inputs, is published.
