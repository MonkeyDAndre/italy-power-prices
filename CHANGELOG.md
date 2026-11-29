# Changelog

All notable changes to this project are documented here. Format based on Keep a Changelog.

## [Unreleased]
### Added
- Project scaffolding, tooling and CI.
- Connectors for ENTSO-E (prices, load, generation), World Bank, ECB, EEX auctions and EEX NGP.
- Validation: schemas, completeness, duplicates, resolution, range, zonal load and gas
  cross-source checks, written to `reports/quality.json`.
- Build step: processed electricity tables (Parquet, yearly partitions) and interim daily gas
  and carbon tables.
- Command-line interface: `fetch`, `validate`, `build`, `all`.
- Documentation: data sources, data dictionary and decision records 0001 to 0004.
- First processed dataset and quality report.
- Metrics: load-weighted Italian national price, generation mix, gas power cost, gas influence
  (hourly, 15-minute, sensitivity), gas vs solar hours, evening peak and ramp, daily spread and
  battery arbitrage upper bound; command `metrics` writes `data/processed/metrics/`.
- Replication report against eleven published Ember figures (`replicate`,
  `reports/replication.json`): 10 match, 1 deviation.
- Methodology document (`docs/methodology.md`) and metric tables in the data dictionary.
- Streamlit dashboard (overview, gas influence, gas vs solar hours, evening peak, daily spread,
  Europe, data explorer, methodology and quality) reading only the committed metric tables.
- Weekly data refresh workflow (`.github/workflows/refresh.yml`), `requirements.txt` for
  Streamlit Community Cloud with a CI staleness check, README sections on running, deploying and
  refreshing.
- `validate --strict`, `metrics --allow-incomplete`; ENTSO-E rate guard (200 requests/min).

### Changed
- `validate` exits with code 1 when a check fails; `all` stops after validation on a failed check
  unless `--allow-fail`.
- `metrics` refuses to run after a build that skipped datasets.
- `build` removes year partitions left by earlier builds.
- ENTSO-E downloads use 12 threads (was 6).
- Replication R3 carries a neutral note: the source value is under verification.
- Data and reports regenerated (data up to 2026-11-27).

### Fixed
- ENTSO-E generation: months where the API mixes tuple and plain column labels are normalised.
- Resolution check for generation tables is computed per series.
- Generation completeness is measured per area (an interval is present if any type reports);
  per-type coverage and required categories are reported separately.
