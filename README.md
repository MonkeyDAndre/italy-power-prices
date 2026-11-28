# Italy's power prices: gas influence, solar hours and the evening peak

Reproducible analysis of Italian electricity prices from public data, following and extending
the methods of published energy think-tank analyses.

> Personal project, not affiliated with or endorsed by any employer. Uses only public data.

## What this project does

The project builds a tested data pipeline and, on top of it, an explorable dashboard that
answers four questions about Italy since 2024:

- **A1 Gas hours vs solar hours:** how do prices differ between gas-dependent hours and solar
  hours, by zone and over time?
- **A2 Evening peak:** what share of evening-peak demand is met by fossil generation and by
  batteries, and how is it changing?
- **A3 Daily price spread:** how large is the gap between the most and least expensive hours of
  the day, by zone?
- **B Gas influence:** in what share of intervals is the price at or above the cost of
  generating with gas, and how does Italy compare with Spain and other neighbours?

The data pipeline downloads, validates and harmonises the data into `data/processed/`. The
metrics and the dashboard are built on those tables. Design: `docs/design/`.

## Data sources

ENTSO-E Transparency Platform (prices, load, generation), World Bank Pink Sheet, ECB, and EEX
(carbon auctions and daily gas index, derived values only). Licences, access, known data issues
and the reasons for excluded sources are in [`docs/data-sources.md`](docs/data-sources.md);
columns and units are in [`docs/data-dictionary.md`](docs/data-dictionary.md); key decisions are
in [`docs/adr/`](docs/adr/). Contains data from the ENTSO-E Transparency Platform.

## Pipeline

    uv sync
    copy .env.example .env        # then add your ENTSO-E token
    uv run italy-power fetch      # download raw data (first ENTSO-E run: long, resumable)
    uv run italy-power validate   # run quality checks, write reports/quality.json
    uv run italy-power build      # write processed tables to data/processed/
    uv run italy-power all        # the three steps in order

`uv run italy-power ...` is the normal form on most machines. Where launcher executables are
blocked (some Windows setups), run the module instead:

    uv run python -m italy_power fetch
    uv run python -m italy_power validate
    uv run python -m italy_power build

`fetch` is resumable (finished monthly files are skipped). `build` skips datasets with a failed
check unless `--allow-fail` is given; see the known issue about generation completeness in
`docs/data-sources.md`.

## Data quality

Every check and its result (pass, warn or fail) is written to
[`reports/quality.json`](reports/quality.json). Real data issues found so far are explained in
`docs/data-sources.md` under "Known data issues".

## Development

    uv run pytest
    uv run ruff check . ; uv run ruff format --check . ; uv run mypy

(or `uv run python -m pytest`, `uv run python -m ruff ...`, `uv run python -m mypy`).
