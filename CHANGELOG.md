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

### Fixed
- ENTSO-E generation: months where the API mixes tuple and plain column labels are normalised.
- Resolution check for generation tables is computed per series.
- Generation completeness is measured per area (an interval is present if any type reports);
  per-type coverage and required categories are reported separately.
