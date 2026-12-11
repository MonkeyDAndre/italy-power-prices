"""Run every check over the raw data and write reports/quality.json."""

from __future__ import annotations

from datetime import date

import pandas as pd

from italy_power import cleaning, config, paths, storage
from italy_power.validation import checks, report, schemas
from italy_power.validation.checks import CheckResult


def validate_electricity(
    today: date, discarded: list[pd.DataFrame] | None = None
) -> list[CheckResult]:
    """Run the checks; out-of-range rows are appended to `discarded` when a list is given."""
    results: list[CheckResult] = []
    for ds in config.ENTSOE_DATASETS:
        is_gen = ds.name == "generation"
        keys = ["timestamp", "psr_type", "direction"] if is_gen else ["timestamp"]
        groups = ["psr_type", "direction"] if is_gen else None
        schema = schemas.GENERATION_SCHEMA if is_gen else schemas.SERIES_SCHEMA
        for area in ds.areas:
            raw = storage.read_raw("entsoe", ds.name, area)
            if raw.empty:
                results.append(CheckResult("presence", ds.name, area, "warn", "no raw data"))
                continue
            low, high = config.VALUE_RANGES[ds.name]
            results += schemas.check_schema(raw, schema, ds.name, area)
            results += checks.check_range(raw, ds.name, area, low, high)
            # The other checks see the data as the build will use it: impossible values removed,
            # so a discarded interval counts as missing in the completeness check.
            df, dropped = cleaning.split_out_of_range(raw, ds.name, area, low, high)
            if discarded is not None:
                discarded.append(dropped)
            results += checks.check_duplicates(df, ds.name, area, keys)
            results += checks.check_coverage(df, ds.name, area, config.START_DATE, today)
            if is_gen:
                # An interval counts as present when at least one production type reports:
                # ENTSO-E omits sporadic types, so per-type completeness is meaningless.
                area_ts = df[["timestamp"]].drop_duplicates().assign(value=0.0, area=area)
                results += checks.check_completeness(area_ts, ds.name, area)
                results += checks.check_type_coverage(df, ds.name, area)
                results += checks.check_categories_present(df, ds.name, area)
                results += checks.check_main_type_coverage(
                    df, ds.name, area, config.MAIN_TYPE_EXEMPTIONS
                )
            else:
                results += checks.check_completeness(df, ds.name, area)
            results += checks.check_resolution(df, ds.name, area, groups)
    zonal = pd.concat([cleaning.read_clean_raw("load", z)[0] for z in config.ITALIAN_ZONES])
    national = cleaning.read_clean_raw("load", config.ITALY)[0]
    if not zonal.empty and not national.empty:
        results += checks.check_zonal_load_sum(zonal, national)
    return results


def validate_fuels() -> list[CheckResult]:
    from italy_power.transform.fuels import worldbank_monthly_eur  # noqa: PLC0415  (avoid import cycle)

    raw = paths.raw_dir()
    ngp_path = raw / "eex_ngp" / "ttf_ngp_history.parquet"
    wb_path = raw / "worldbank" / "natural_gas_europe.parquet"
    fx_path = raw / "ecb" / "usd_eur.parquet"
    if not (ngp_path.exists() and wb_path.exists() and fx_path.exists()):
        return [CheckResult("presence", "gas", "all", "warn", "gas sources not all downloaded")]
    monthly = worldbank_monthly_eur(pd.read_parquet(wb_path), pd.read_parquet(fx_path))
    return checks.check_gas_cross_source(pd.read_parquet(ngp_path), monthly, "eex_ngp")


def validate_all(today: date) -> list[CheckResult]:
    discarded: list[pd.DataFrame] = []
    results = validate_electricity(today, discarded) + validate_fuels()
    report.write_report(results, paths.reports_dir() / "quality.json")
    cleaning.write_discarded_log(discarded, paths.reports_dir() / "discarded_values.csv")
    return results
