import json
from datetime import date

import pandas as pd

from italy_power import paths, storage
from italy_power.validation import report, run, schemas
from italy_power.validation.checks import CheckResult


def _write_month(dataset: str, area: str, start: str, end: str, value: float = 50.0) -> None:
    ts = pd.date_range(start, end, freq="1h", tz="Europe/Rome", inclusive="left").tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "value": value, "area": area})
    storage.write_parquet(df, storage.raw_path("entsoe", dataset, area, date.fromisoformat(start)))


def test_report_roundtrip_and_failed_datasets(tmp_path) -> None:
    results = [
        CheckResult("range", "day_ahead_prices", "IT_NORD", "fail", "x"),
        CheckResult("coverage", "load", "IT", "warn", "y"),
    ]
    path = tmp_path / "quality.json"
    report.write_report(results, path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["summary"] == {"pass": 0, "warn": 1, "fail": 1}
    assert report.read_report(path) == results
    assert report.failed_datasets(results) == {"day_ahead_prices"}


def test_validate_electricity_runs_checks_on_raw_files() -> None:
    _write_month("day_ahead_prices", "IT_NORD", "2024-01-01", "2024-02-01")
    results = run.validate_electricity(today=date(2024, 1, 31))
    names = {(r.check, r.dataset, r.area) for r in results}
    assert ("completeness", "day_ahead_prices", "IT_NORD") in names
    assert ("schema", "day_ahead_prices", "IT_NORD") in names
    assert all(r.status != "fail" for r in results if r.area == "IT_NORD")


def test_schema_accepts_ns_and_us_utc_and_rejects_naive() -> None:
    ts = pd.date_range("2024-01-01", periods=3, freq="1h", tz="UTC")
    base = pd.DataFrame({"timestamp": ts, "value": [1.0, 2.0, 3.0], "area": "IT"})
    for unit in ("ns", "us"):
        df = base.assign(timestamp=base["timestamp"].astype(f"datetime64[{unit}, UTC]"))
        assert schemas.check_schema(df, schemas.SERIES_SCHEMA, "load", "IT")[0].status == "pass"
    naive = base.assign(timestamp=base["timestamp"].dt.tz_localize(None))
    assert schemas.check_schema(naive, schemas.SERIES_SCHEMA, "load", "IT")[0].status == "fail"


def test_missing_area_is_reported_as_warning() -> None:
    results = run.validate_electricity(today=date(2024, 1, 31))
    missing = [r for r in results if r.check == "presence" and r.area == "IT_SARD"]
    assert missing
    assert missing[0].status == "warn"


def test_validate_all_writes_quality_report() -> None:
    _write_month("day_ahead_prices", "IT_NORD", "2024-01-01", "2024-02-01")
    run.validate_all(today=date(2024, 1, 31))
    assert (paths.reports_dir() / "quality.json").exists()


def test_validate_generation_completeness_is_area_level() -> None:
    ts = pd.date_range(
        "2024-01-01", "2024-02-01", freq="1h", tz="Europe/Rome", inclusive="left"
    ).tz_convert("UTC")
    solar = pd.DataFrame({"timestamp": ts, "psr_type": "Solar", "value": 5.0})
    geo = pd.DataFrame({"timestamp": ts[::2], "psr_type": "Geothermal", "value": 1.0})
    df = pd.concat([solar, geo]).assign(direction="generation", area="IT")
    storage.write_parquet(df, storage.raw_path("entsoe", "generation", "IT", date(2024, 1, 1)))
    results = run.validate_electricity(today=date(2024, 1, 31))
    gen = {r.check: r for r in results if r.dataset == "generation" and r.area == "IT"}
    assert gen["completeness"].status == "pass"
    assert "type_coverage" in gen


def test_validate_generation_runs_main_type_coverage() -> None:
    ts = pd.date_range(
        "2024-01-01", "2024-02-01", freq="1h", tz="Europe/Rome", inclusive="left"
    ).tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "psr_type": "Solar", "value": 5.0}).assign(
        direction="generation", area="IT"
    )
    storage.write_parquet(df, storage.raw_path("entsoe", "generation", "IT", date(2024, 1, 1)))
    results = run.validate_electricity(today=date(2024, 1, 31))
    gen = {r.check: r for r in results if r.dataset == "generation" and r.area == "IT"}
    assert gen["main_type_coverage"].status == "pass"


def test_out_of_range_value_is_discarded_logged_and_not_fatal() -> None:
    # Real case: ENTSO-E published 20,836,580 MW for Swiss load on 2026-12-03 23:00 UTC.
    ts = pd.date_range(
        "2026-12-01", "2026-12-08", freq="1h", tz="Europe/Zurich", inclusive="left"
    ).tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "value": 8_000.0, "area": "CH"})
    df.loc[df["timestamp"] == pd.Timestamp("2026-12-03 23:00", tz="UTC"), "value"] = 20_836_580.0
    storage.write_parquet(df, storage.raw_path("entsoe", "load", "CH", date(2026, 12, 1)))

    results = run.validate_all(today=date(2026, 12, 7))

    ch = {r.check: r for r in results if r.dataset == "load" and r.area == "CH"}
    assert ch["range"].status == "warn"
    assert ch["completeness"].status == "warn"  # the discarded hour now counts as missing
    assert "1 of" in ch["completeness"].detail
    assert all(r.status != "fail" for r in results)
    log = pd.read_csv(paths.reports_dir() / "discarded_values.csv")
    assert log[["dataset", "area"]].to_numpy().tolist() == [["load", "CH"]]
    assert log.loc[0, "timestamp"] == "2026-12-03T23:00:00+00:00"
    assert log.loc[0, "value"] == 20_836_580.0
