# Italy's power prices: gas, solar hours and the evening peak

An analysis of Italian wholesale electricity prices built only from public data. It asks four
questions: how often gas sets the price of power, how much cheaper the midday solar hours are,
who supplies demand in the evening once solar has gone, and how much the daily price swing is
worth to a battery. Italy is compared with seven neighbouring markets: Spain, France,
Germany-Luxembourg, Austria, Switzerland, Slovenia and Greece.

**Live dashboard: <https://italy-power-prices.streamlit.app/>**

![Home page of the dashboard: headline figures and the monthly average price of Italy and Spain](docs/images/home.png)

The project has two parts:

- a **data pipeline** (Python package `italy_power`) that downloads the data, checks its
  quality and computes a set of metric tables;
- a **Streamlit dashboard** (`app/`) that reads only those metric tables and lets you explore
  them by country, period and hour.

The data are refreshed automatically twice a week by GitHub Actions. Every number shown in
the dashboard is computed from the data when the page loads; none is typed in by hand.

## Main findings

Data up to 27 November 2026. 2025 is the latest full year.

1. **Gas sets the price most of the time in Italy.** In 2025 the Italian day-ahead price was at
   or above the cost of producing power from gas in 79.5 % of hours, against 26.7 % in Spain
   (2026 to date: 77.9 % and 24.4 %).
2. **Italian power is expensive.** The load-weighted day-ahead price averaged €119/MWh in 2025,
   74 % above Spain's €68/MWh, and the highest of the eight countries compared.
3. **Solar hours are cheaper, but only a little.** In 2025 Italian power cost €112.1/MWh in the
   solar hours (07:00-16:00) against €125.0/MWh in the gas-peak hours (night and evening): a
   discount of 10 %, against 39 % in Spain.
4. **Fossil plants still meet about half of the evening peak.** At 19:00-20:00 fossil generation
   covered 47.4 % of Italian demand in 2025; batteries covered 1.75 % (2.87 % in 2026 to date).
5. **The daily price swing is wide.** The gap between the seven most and least expensive hours of
   the day averaged €47.7/MWh in 2025 and €68.2/MWh in 2026 to date. At most, a 2-hour battery
   cycling once a day could have earned about €89 per MW per day in 2025 (an upper bound, see
   the methodology).

## The dashboard

| Page | What it shows |
|---|---|
| **Home** | Headline figures for the latest year and the monthly average price, Italy against any of the other countries. |
| **Gas influence** | What "gas-influenced" means and how the gas power cost is calculated; the share of gas-influenced hours by country, month and hour; how far prices sit from the gas cost; the effect of wind and solar; how much the result depends on the assumed plant efficiency. |
| **Gas vs solar hours** | The discount of solar hours against gas-peak hours, by country, month and type of day (weekday or weekend); prices in solar-rich and gas-dependent hours; hours at zero or negative prices. |
| **Evening peak** | Who meets demand at 19:00-20:00 (fossil plants, batteries); the average day by season; how fast demand net of solar and wind rises in the evening. |
| **Daily spread** | The gap between the dearest and cheapest hours of each day, its link with solar output, and the most a 2- or 4-hour battery could earn from it. |
| **Data explorer** | Any metric table, with a guide to what each table and column means, a quick chart and CSV download. |
| **Methodology & quality** | Definitions and assumptions, the results of every data check, sources and licences. |

Each page explains its concepts first, then shows the results. Charts state their finding in
the title, and every chart has its data table and a CSV download underneath. The sidebar filters
choose the countries and the period. All hours are each country's local time.

A few charts from the dashboard:

**Gas influence.** In Italy gas sets the price in almost every evening hour; the midday solar
hours of spring and summer are the main exception.

![Heatmap of the share of gas-set prices in Italy by month and local hour](docs/images/gas_influence_heatmap.png)

**Gas vs solar hours.** On weekdays Italian solar hours are barely cheaper than gas-peak hours;
on weekends, with lower demand, the discount is much larger. Every other country shows a larger
discount than Italy.

![Discount of solar hours against gas-peak hours on weekdays and weekends, by country](docs/images/gas_vs_solar_weekday_weekend.png)

**Evening peak.** The average summer day in Italy: solar covers midday, then gas takes over as
the sun sets while demand peaks at 19:00-21:00.

![Average summer day in Italy: load and generation by source, hour by hour](docs/images/evening_peak_daily_profile.png)

**Daily spread.** The monthly mean gap between the dearest and cheapest hours of the day, for the
eight countries.

![Monthly mean daily price spread by country](docs/images/daily_spread_monthly.png)

**Data explorer.** Every metric table can be browsed, charted and downloaded, with a guide to
what each table and column means.

![Data explorer with the guide to the metric tables](docs/images/data_explorer.png)

## How it works

```
 public sources                pipeline (src/italy_power)                       dashboard (app/)

 ENTSO-E  ─┐
 EEX      ─┤  fetch ──► data/raw ──► validate ──► build ──► metrics ──► data/processed/metrics ──► Streamlit pages
 World Bank┤           (not committed)  │        (data/processed)                 (committed)
 ECB      ─┘                            └──► reports/quality.json ────────────────────────────────► Methodology & quality
```

1. **Fetch** (`sources/`): one connector per source downloads monthly files into `data/raw/`.
   Downloads are resumable: files already present are skipped.
2. **Validate** (`validation/`): checks schema, completeness, value ranges, duplicates, the sum of
   the Italian zones against Italy, the presence of the main generation types and the agreement
   of two gas price sources. Each result (pass, warn or fail) goes to `reports/quality.json`.
   Values outside the physical range (for example a negative load) are discarded and treated as
   missing; every discarded value is listed in `reports/discarded_values.csv`. Missing data and
   discarded values are warnings and never stop the pipeline; a structural problem (wrong
   schema, duplicated rows) is a failure and does.
3. **Build** (`transform/`): turns the raw files into clean tables in UTC, one per dataset and
   year, in `data/processed/`.
4. **Metrics** (`metrics/`): computes the tables the dashboard reads, in
   `data/processed/metrics/`: hourly prices with load, the generation mix, the daily gas power
   cost, gas-influenced hours, prices by hour window, the daily spread, the evening peak and
   others. The Data explorer and [`docs/data-dictionary.md`](docs/data-dictionary.md) describe
   each one.
5. **Dashboard** (`app/`): queries the metric tables with DuckDB directly on the Parquet files.
   It never downloads anything and needs no credentials.

Two definitions recur throughout:

- **Italy** is a single national price: the average of the seven Italian bidding-zone prices,
  weighted by each zone's demand, hour by hour. The zones are kept in the metric tables and
  can be explored in the Data explorer.
- **Gas power cost**: the cost of producing one more MWh with a typical gas plant that day,
  `gas price / 0.50 + 0.37 tCO₂/MWh × carbon price + €2/MWh`. An hour is gas-influenced when
  the price is at or above it.

Full definitions, assumptions and limitations are in [`docs/methodology.md`](docs/methodology.md).

## Data sources

| Source | Used for | Access |
|---|---|---|
| [ENTSO-E Transparency Platform](https://transparency.entsoe.eu) | Day-ahead prices, actual load, actual generation by type, 2024 onwards | REST API, free personal token |
| [EEX](https://www.eex.com) | Daily TTF gas price (Neutral Gas Price) and EU carbon allowance auction price | Public files |
| [World Bank Pink Sheet](https://www.worldbank.org/en/research/commodity-markets) | Monthly TTF gas price, used where no daily price is available | Public file |
| [ECB Data Portal](https://data.ecb.europa.eu) | USD/EUR exchange rate, to convert the World Bank price | Public API |

EEX does not allow its data to be republished, so its raw prices are never committed. Only
derived values, such as the daily gas power cost, are published. Licences, access details and
known data issues are in [`docs/data-sources.md`](docs/data-sources.md).

## Repository structure

```
app/                      Streamlit dashboard
  Home.py                 landing page
  pages/                  one file per page, numbered in menu order
  components/             shared code: data access (DuckDB), charts, filters, colours, titles
src/italy_power/          data pipeline
  cli.py                  command-line entry point (italy-power ...)
  config.py               areas, datasets, time zones, thresholds
  sources/                connectors: entsoe, eex_ngp, eex_auctions, worldbank, ecb
  validation/             data checks and the quality report
  transform/              raw files to processed tables, gas and carbon prices
  metrics/                metric tables: prices, mix, gas_cost, gas_influence, hours,
                          spread, evening_peak
  replication.py          comparison with published figures (docs/validation.md)
data/processed/           processed tables (committed)
data/processed/metrics/   metric tables read by the dashboard (committed)
data/raw/, data/interim/  downloads and restricted inputs (local only, git-ignored)
reports/                  quality.json (data checks) and replication.json
docs/                     methodology, data dictionary, data sources, validation,
                          decision records (adr/), design notes and plans, images/ (screenshots)
tests/                    unit tests for the pipeline (no network) and dashboard tests
.github/workflows/        ci.yml (tests on every push) and refresh.yml (data refresh)
```

## Run it locally

Requirements: Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

    uv sync
    uv run streamlit run app/Home.py

The dashboard works straight away from the committed metric tables. Where launcher executables
are blocked (some Windows setups), use `uv run python -m streamlit run app/Home.py`.

To rebuild the data yourself you need a free ENTSO-E token (register on the Transparency
Platform and request API access):

    copy .env.example .env          # on macOS/Linux: cp .env.example .env; then add your token
    uv run italy-power fetch        # download raw data (first ENTSO-E run: one to a few hours)
    uv run italy-power validate     # data checks, writes reports/quality.json
    uv run italy-power build        # processed tables in data/processed/
    uv run italy-power metrics      # metric tables in data/processed/metrics/
    uv run italy-power replicate    # comparison with published figures, reports/replication.json
    uv run italy-power all          # all of the above

`validate` exits with code 1 when a check fails (schema or duplicates; missing or out-of-range
values only warn), and `build` skips datasets whose checks failed unless `--allow-fail` is given.

Tests and code checks:

    uv run pytest
    uv run ruff check . ; uv run ruff format --check . ; uv run mypy

## Automated refresh and deployment

- **CI** ([`ci.yml`](.github/workflows/ci.yml)) runs the tests on Python 3.12 and 3.14 on every
  push.
- **Data refresh** ([`refresh.yml`](.github/workflows/refresh.yml)) runs every Monday and
  Thursday at 06:00 UTC, or on demand. It runs `italy-power all` and commits only the metric
  tables and the reports. It needs the repository secret `ENTSOE_API_KEY`. Raw downloads are
  kept between runs in the GitHub Actions cache. EEX publishes only the last 60 days of gas
  prices, so before committing, a guard step checks that the daily gas history has not
  shrunk.
- **Dashboard** is deployed on Streamlit Community Cloud from the `main` branch
  (`app/Home.py`). Dependencies come from `requirements.txt`, generated from `uv.lock`:

      uv export --locked --no-dev --no-hashes --no-header --format requirements-txt -o requirements.txt

## Documentation

- [Methodology](docs/methodology.md): definitions, assumptions, limitations
- [Data dictionary](docs/data-dictionary.md): every table and column, with units
- [Data sources](docs/data-sources.md): licences, access, known data issues
- [Validation](docs/validation.md): results compared with published figures
- [Decision records](docs/adr/): data sources, gas prices, storage format
- [Use of AI assistants](docs/methodology.md#11-disclosure-of-ai-use)

## Licence and attribution

Code under the [MIT licence](LICENSE). Contains data from the ENTSO-E Transparency Platform.
Restricted source data are never committed; only derived values are published.

Personal project, not affiliated with or endorsed by any employer. Uses only public data.
