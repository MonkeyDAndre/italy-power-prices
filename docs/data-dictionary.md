# Data dictionary

All timestamps are timezone-aware **UTC** instants. Local-time logic (each area's local time:
Europe/Rome, Europe/Athens for GR) is applied when querying; "date" columns are plain calendar dates. Processed tables are committed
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
| `price_eur_mwh` | float | €/MWh | Day-ahead clearing price of the interval, as published by ENTSO-E. Negative values are valid. |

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

## Metric tables (committed)

Built by `italy-power metrics` from the processed and interim tables, one file each in
`data/processed/metrics/<table>.parquet`. Definitions and formulas are in
[`methodology.md`](methodology.md). Common derived columns: `local_date` (calendar day in
the area's local time), `local_hour` (0–23, hour-beginning, area's local time), `month` (first day of the local
month), `weekend` (Saturday or Sunday), `season` (`winter` Dec–Feb, `spring`, `summer`,
`autumn`). No table contains raw EEX gas or carbon prices. Derived daily gas power cost and per-interval
gap are published with EEX's agreement (`gas_cost_daily`, and `srmc_eur_mwh` / `gap_eur_mwh` in
the flag tables); see data-sources.md, "EEX agreement on derived values".

### `prices_hourly` — hourly prices, all areas and Italy

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | 7 Italian zones, `IT` (load-weighted national price) and 7 neighbours. |
| `timestamp` | datetime64, UTC | | Start of the hour. |
| `price_eur_mwh` | float | €/MWh | Day-ahead price; mean of the quarter-hours from the 15-minute switch. |
| `load_mw` | float | MW | Hourly mean load; empty where ENTSO-E has no load for the hour. |

### `prices_15min` — 15-minute prices, Italian areas

Same columns as `prices_hourly`, native 15-minute intervals from 2025-10-01, Italian zones and
`IT` only.

### `mix_hourly` — hourly generation mix

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | `IT`, the seven Italian zones and the seven neighbours. |
| `timestamp` | datetime64, UTC | | Start of the hour. |
| `load_mw` | float | MW | Actual total load. |
| `total_generation_mw` | float | MW | Sum of all generation types except storage (pumped storage, batteries). |
| `solar_mw`, `wind_mw`, `renewable_mw`, `gas_mw`, `fossil_mw` | float | MW | Generation by category (methodology §4). |
| `battery_mw` | float | MW | `Energy storage` discharge; NaN (not available) for every hour before the area's first storage row, and for areas that never report it. |
| `battery_charge_mw` | float | MW | `Energy storage` charging (consumption direction); NaN before storage reporting starts (as `battery_mw`), 0 when reporting but not charging. |
| `solar_share`, `wind_solar_share`, `renewable_share`, `gas_share`, `fossil_share` | float | 0–1 | Category / total generation; empty if total generation is 0. |

### `gas_cost_monthly` — monthly gas power cost

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `month` | datetime64 | | First day of the calendar month. |
| `srmc_eur_mwh` | float | €/MWh | Mean over the month's days of the daily `gas / 0.5 + 0.37 × EUA + 2` (derived; inputs not published). |
| `gas_source` | string | | Gas source used on most days of the month (`eex_ngp` or `worldbank_monthly`). |
| `days` | int | | Days with a gas power cost in the month. |

The daily values are published as `gas_cost_daily` (below).

### `gas_cost_daily` — daily gas power cost

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `date` | datetime64 | | Calendar day. |
| `srmc_eur_mwh` | float | €/MWh | Daily `gas / 0.5 + 0.37 × EUA + 2` (derived; raw EEX prices are not published). |
| `gas_source` | string | | Gas source of that day (`eex_ngp` or `worldbank_monthly`). |

### `gas_gap_monthly` — monthly distribution of the gap to the gas power cost

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | As in `gas_influence_hourly`. |
| `month` | datetime64 | | First day of the local month. |
| `intervals` | int | | Hours with a price and a gas power cost. |
| `q10`, `q25`, `q50`, `q75`, `q90` | float | €/MWh | Quantiles of the hourly gap `price − gas power cost of the local day`. |

### `gas_influence_hourly`, `gas_influence_15min` — interval flags

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area`, `timestamp` | | | As in the price tables (15-minute table: Italian areas from 2025-10-01). |
| `local_date`, `local_hour`, `month`, `weekend`, `season` | | | Local-time columns (see above). |
| `price_eur_mwh` | float | €/MWh | Day-ahead price of the interval. |
| `srmc_eur_mwh` | float | €/MWh | Gas power cost of the local day (derived; see `gas_cost_daily`). |
| `gap_eur_mwh` | float | €/MWh | `price_eur_mwh − srmc_eur_mwh`. |
| `influenced` | bool | | `price ≥` gas power cost of the local day. |
| `gas_source` | string | | Gas price source of that day. |

Days without a gas power cost (the current day) are absent.

### `gas_influence_sensitivity` — gas influence under alternative assumptions

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `scenario` | string | | `efficiency_45`, `efficiency_50`, `efficiency_55` (blended gas price), `monthly_gas_only` (World Bank monthly price every day, 50 %). |
| `area` | string | | All price areas. |
| `month` | datetime64 | | First day of the local month. |
| `intervals` | int | | Hourly intervals counted. |
| `influenced_share` | float | 0–1 | Share of intervals with price ≥ gas power cost. |

`monthly_gas_only` has no rows for months the World Bank has not yet published.

### `daily_spread` — daily spread and battery arbitrage

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | All price areas. |
| `local_date`, `month` | datetime64 | | Local day and month. |
| `hours` | int | | Hourly prices in the day (days with fewer than 20 are skipped). |
| `spread_eur_mwh` | float | €/MWh | Mean of the 7 highest minus mean of the 7 lowest hourly prices. |
| `arbitrage_2h_eur_mw`, `arbitrage_4h_eur_mw` | float | € per MW per day | `0.85 × Σ top d − Σ bottom d` hourly prices; upper bound, perfect foresight. |
| `solar_share_daily` | float | 0–1 | Daily solar / total generation; empty for areas without generation data. |

### `evening_peak_daily` — the 19–20h hour of each day

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | `IT`, the seven Italian zones and the seven neighbours. |
| `local_date`, `month` | datetime64 | | Local day and month. |
| `load_mw`, `fossil_mw`, `battery_mw` | float | MW | Values in local hour 19. Period shares are ratios of sums. |

### `evening_ramp_daily` — evening net-load ramp

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area` | string | | `IT`, the seven Italian zones and the seven neighbours. |
| `local_date` | datetime64 | | Local day. |
| `trough_mw` | float | MW | Minimum net load (load − solar − wind) in local hours 10–16. |
| `peak_mw` | float | MW | Maximum net load in local hours 16–22. |
| `ramp_mw_per_hour` | float | MW/h | `(peak − trough) / hours between them` (at least 1). |

### `hour_windows_monthly` — prices by fixed hour window

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area`, `month` | | | Area and first day of the month. |
| `window` | string | | `gas_peak`, `solar` or `other` (fixed local-hour windows). |
| `intervals` | int | | Hourly intervals in the group. |
| `price_eur_mwh` | float | €/MWh | Mean price. |
| `zero_or_negative` | int | | Count of intervals with price <= 0. |

### `mix_classes_monthly` — prices by generation-mix class

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area`, `month` | | | Area and first day of the month. |
| `mix_class` | string | | Class from `classify_by_mix` (hourly mix). |
| `intervals` | int | | Hourly intervals in the group. |
| `price_eur_mwh` | float | €/MWh | Mean price. |

### `gas_influence_wind_solar` — gas influence by wind+solar share

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area`, `year` | | | Area and calendar year. |
| `wind_solar_bin` | float | 0–1 | Lower edge of the wind+solar share decile. |
| `intervals` | int | | Hourly intervals in the bin. |
| `influenced_share` | float | 0–1 | Share of intervals flagged as gas-influenced. |

### `daily_profile_seasonal` — mean daily profile by year and season

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `area`, `year`, `season`, `local_hour` | | | Group keys (local hour 0–23). |
| `load_mw`, `solar_mw`, `wind_mw`, `gas_mw`, `fossil_mw`, `battery_mw`, `battery_charge_mw` | float | MW | Mean over the group; battery columns NaN where not reported. |

Battery shares of demand in evening summaries use as denominator only the load of hours where battery data is reported (fossil share uses all hours); windows with no battery data are NaN / not available.

## Interim tables (not committed)

### `gas_daily` — daily TTF gas price (restricted values)

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `date` | datetime64 | | Calendar day, from 2024-01-01 to the build day. |
| `ttf_eur_mwh` | float | €/MWh | TTF price used for that day (see priority below). Empty where no source covers the day. |
| `gas_source` | string | | `eex_ngp` (EEX Neutral Gas Price for that delivery day), `worldbank_monthly` (monthly average of the month containing the day), or `missing`. |

### `carbon_daily` — daily EUA price (restricted values)

| Column | Type | Unit | Meaning |
|---|---|---|---|
| `date` | datetime64 | | Calendar day. |
| `eua_eur_t` | float | €/tCO₂ | EUA primary auction clearing price, carried forward on days without an auction (mean if several auctions on one day). |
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
  to €/MWh with `1 MMBtu = 0.293071 MWh` and the monthly mean of the ECB daily USD/EUR
  reference rate. Every day of a month gets the same value.
- **EUA primary auction vs EUA futures.** The carbon price is the clearing price of EEX primary
  market auctions (auction days only, carried forward in between). Ember uses front-December
  futures. The auction price is usually close but not identical; expect small differences in the
  gas power cost.
- **Gas power cost.** Built from the above (`gas_price / 0.5 + 0.37 x carbon_price + 2`);
  the derived daily cost is published (`gas_cost_daily`, `gas_cost_monthly`).
