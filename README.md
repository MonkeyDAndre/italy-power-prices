# Italy's power prices: gas influence, solar hours and the evening peak

Reproducible analysis of Italian electricity prices from public data, following and extending
the methods of published energy think-tank analyses: a tested data pipeline, a set of metric
tables and an explorable Streamlit dashboard.

> Personal project, not affiliated with or endorsed by any employer. Uses only public data.

## What it shows

Five findings, computed by the pipeline from the data up to **2026-11-27** (run of 2026-11-29;
2025 is the latest full year, 2026 is year to date). The dashboard computes the same numbers at
run time; none is typed in by hand.

1. **Gas sets the price most of the time in Italy, rarely in Spain.** In 2025 the Italian price
   was at or above the cost of gas generation in 79.5 % of hours, against 26.7 % in Spain
   (2026 to date: 77.9 % and 24.4 %).
2. **Italian power is expensive.** The load-weighted day-ahead price averaged 119 EUR/MWh in
   2025, 74 % above Spain's 68 EUR/MWh.
3. **Solar hours are cheaper than gas-peak hours, but by little.** In 2025 the load-weighted
   Italian price in solar hours (7-15h) was 112.1 EUR/MWh, 12.8 EUR/MWh (10 %) below the
   125.0 EUR/MWh of gas-peak hours (0-5h and 17-22h); on a simple mean the figures are 108.5
   and 121.2 EUR/MWh.
4. **Fossil generation still meets half of the evening peak.** At 19-20h in 2025 fossil
   generation covered 47.4 % of demand and batteries 1.75 % (2.88 % in 2026 to date).
5. **The daily spread is wide.** The gap between the seven most and least expensive hours of the
   day averaged 47.7 EUR/MWh in 2025 and 68.3 EUR/MWh in 2026 to date; the upper bound for a 2 h
   battery (one cycle a day, 85 % round trip) is 89 EUR per MW per day in 2025.

The replication report compares our results with eleven figures published by Ember: 10 match
within the stated tolerance and 1 deviates (an Italian midday price whose source value is under
verification). Definitions, limitations and the replication table are in
[`docs/methodology.md`](docs/methodology.md).

Screenshots are not included yet.

## Run the dashboard locally

    uv sync
    uv run streamlit run app/Home.py

Where launcher executables are blocked (some Windows setups), run the module instead:

    uv run python -m streamlit run app/Home.py

The app reads only the committed metric tables in `data/processed/metrics/`, `reports/` and the
documents in `docs/`. It needs no ENTSO-E token and never downloads anything.

## Deploy on Streamlit Community Cloud

1. Push the repository to GitHub (private is fine).
2. On [share.streamlit.io](https://share.streamlit.io) create an app from the repository, branch
   `main`, main file `app/Home.py`.
3. Python version: choose 3.12, the safe choice (the project requires 3.12 or newer; whether 3.14
   is offered by the platform was not verified). Dependencies come from `requirements.txt`,
   which installs the package itself (`-e .`).
4. No secrets are needed for the app. To share it privately, set the app to private and invite
   viewers by email.

`requirements.txt` is generated from `uv.lock`; CI fails if it is stale. Regenerate it with:

    uv export --locked --no-dev --no-hashes --no-header --format requirements-txt -o requirements.txt

## Weekly data refresh

[`.github/workflows/refresh.yml`](.github/workflows/refresh.yml) runs every Monday and Thursday at
06:00 UTC (and on demand): `italy-power all`, then commits only `data/processed/metrics` and
`reports` (the app reads nothing else; CI rebuilds the other processed tables from the raw
cache, so the repository does not grow by the full processed data at each run). It needs the
repository secret `ENTSOE_API_KEY`. `all` stops with a non-zero exit code right after validation
if any data check fails, so nothing is built or committed from bad data.

The raw-data cache (`data/raw`, `data/interim`) keeps the EEX daily gas history between runs,
because EEX publishes only the last 60 days. If the cache is evicted (GitHub drops caches unused
for 7 days), the daily gas history restarts from the last 60 days (the World Bank monthly series
covers the rest), and the first run without a cache downloads the ENTSO-E history again, which
takes about one to two hours. Two runs a week keep the cache well inside that 7-day window, and
a guard step (`italy-power check-eex-history`) fails the job before committing if the new
`gas_cost_daily` table has fewer `eex_ngp` days than the committed one, so a lost cache cannot
silently change published numbers; restore the cache (or re-run once it is rebuilt) before
publishing.

Each run saves a new cache under the key `raw-data-<run id>`, so keys accumulate (GitHub evicts
the oldest once the repository exceeds its cache quota). Nothing prunes them automatically. To
clean up, list them with `gh cache list --key raw-data-` and delete old ones, keeping the newest,
for example `gh cache delete <id>` (or in the repository's Actions > Caches page).

## Pipeline

    uv sync
    copy .env.example .env        # then add your ENTSO-E token
    uv run italy-power fetch      # download raw data (first ENTSO-E run: long, resumable)
    uv run italy-power validate   # run quality checks, write reports/quality.json
    uv run italy-power build      # write processed tables to data/processed/
    uv run italy-power metrics    # write metric tables to data/processed/metrics/
    uv run italy-power replicate  # compare with published figures, write reports/replication.json
    uv run italy-power all        # all of the above

Where launcher executables are blocked, use the module form, for example
`uv run python -m italy_power validate`.

- `fetch` is resumable (finished monthly files are skipped). ENTSO-E downloads use 12 threads
  behind a rate guard of 200 requests per minute (the platform allows 400 per token); both are
  constants in `src/italy_power/config.py`.
- `validate` exits with code 1 when a check fails (`--strict`: also when one warns).
- `build` skips datasets with a failed check unless `--allow-fail` is given, removes year
  partitions left by earlier builds, and records what it skipped; `metrics` refuses to run after
  a build that skipped datasets (`--allow-incomplete` overrides).

## Data quality

Every check and its result (pass, warn or fail) is written to
[`reports/quality.json`](reports/quality.json) and shown on the dashboard. Real data issues found
so far are explained in `docs/data-sources.md` under "Known data issues".

## Project structure

    src/italy_power/     pipeline: sources/ (connectors), validation/, transform/, metrics/,
                         replication.py, cli.py
    app/                 Streamlit dashboard: Home.py, pages/, components/
    data/processed/      committed tables; metrics/ is what the dashboard reads
    reports/             quality.json and replication.json
    docs/                methodology, data sources, data dictionary, decision records, design
    tests/               unit tests (no network) and dashboard tests

## Documentation

- Data sources, licences, access and known issues: [`docs/data-sources.md`](docs/data-sources.md)
- Columns and units: [`docs/data-dictionary.md`](docs/data-dictionary.md)
- Methodology, limitations and replication: [`docs/methodology.md`](docs/methodology.md)
- Key decisions: [`docs/adr/`](docs/adr/)
- Use of AI assistants: [`docs/methodology.md`](docs/methodology.md#13-disclosure-of-ai-use)

Contains data from the ENTSO-E Transparency Platform. Raw data from restricted sources is never
committed; only derived values are published.

## Development

    uv run pytest
    uv run ruff check . ; uv run ruff format --check . ; uv run mypy

(or `uv run python -m pytest`, `uv run python -m ruff ...`, `uv run python -m mypy`).
