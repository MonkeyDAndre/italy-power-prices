import pandas as pd
import pytest

from italy_power import config, paths, storage
from italy_power.metrics import build
from italy_power.transform import tables


def _write_processed() -> None:
    ts = pd.date_range("2026-03-02 00:00", periods=24, freq="1h", tz="Europe/Rome").tz_convert(
        "UTC"
    )
    zones = list(config.ITALIAN_ZONES)
    prices = pd.DataFrame(
        [
            {"area": z, "timestamp": t, "resolution_minutes": 60, "price_eur_mwh": 100.0 + i}
            for z in [*zones, "ES"]
            for i, t in enumerate(ts)
        ]
    )
    load = pd.DataFrame(
        [
            {"area": z, "timestamp": t, "resolution_minutes": 60, "load_mw": 1000.0}
            for z in [*zones, "IT", "ES"]
            for t in ts
        ]
    )
    gen = pd.DataFrame(
        [
            {
                "area": a,
                "timestamp": t,
                "resolution_minutes": 60,
                "psr_type": p,
                "direction": "generation",
                "mw": 500.0,
            }
            for a in ["IT", "ES"]
            for t in ts
            for p in ("Solar", "Fossil Gas")
        ]
    )
    tables.write_partitioned(prices, "prices")
    tables.write_partitioned(load, "load")
    tables.write_partitioned(gen, "generation")
    day = pd.to_datetime(["2026-03-02"])
    storage.write_parquet(
        pd.DataFrame({"date": day, "ttf_eur_mwh": [40.0], "gas_source": ["eex_ngp"]}),
        paths.interim_dir() / "gas_daily.parquet",
    )
    storage.write_parquet(
        pd.DataFrame({"date": day, "eua_eur_t": [80.0], "carbon_source": ["eex_auction"]}),
        paths.interim_dir() / "carbon_daily.parquet",
    )
    storage.write_parquet(
        pd.DataFrame({"month": [pd.Timestamp("2026-03-01")], "usd_per_mmbtu": [12.0]}),
        paths.raw_dir() / "worldbank" / "natural_gas_europe.parquet",
    )
    storage.write_parquet(
        pd.DataFrame({"date": day, "usd_per_eur": [1.1]}),
        paths.raw_dir() / "ecb" / "usd_eur.parquet",
    )


def test_build_metrics_writes_every_table() -> None:
    _write_processed()
    rows = build.build_metrics()
    assert set(rows) == set(build.METRIC_TABLES)
    for name in build.METRIC_TABLES:
        assert (paths.processed_dir() / "metrics" / f"{name}.parquet").exists()
    hourly = build.read_metric("prices_hourly")
    assert "IT" in set(hourly["area"])
    # SRMC = 40/0.5 + 0.37*80 + 2 = 111.6; prices 100..123 -> hours 12..23 are influenced
    influence = build.read_metric("gas_influence_hourly")
    it = influence[influence["area"] == "IT"]
    assert it["influenced"].sum() == 12
    # Only monthly gas-cost aggregates are published: per-day values would reveal EEX prices.
    assert "srmc_eur_mwh" not in influence.columns
    assert "gap_eur_mwh" not in influence.columns
    assert {"influenced", "gas_source"} <= set(influence.columns)
    assert "srmc_eur_mwh" not in build.read_metric("gas_influence_15min").columns
    assert not (paths.processed_dir() / "metrics" / "gas_cost_daily.parquet").exists()
    daily = pd.read_parquet(paths.interim_dir() / "gas_cost_daily.parquet")  # local only
    assert list(daily.columns) == ["date", "srmc_eur_mwh", "gas_source"]
    cost = build.read_metric("gas_cost_monthly")
    assert list(cost.columns) == ["month", "srmc_eur_mwh", "gas_source", "days"]
    assert cost["srmc_eur_mwh"].iloc[0] == pytest.approx(111.6)
    gap = build.read_metric("gas_gap_monthly")
    assert {"area", "month", "intervals", "q10", "q50", "q90"} <= set(gap.columns)
    it_gap = gap[gap["area"] == "IT"].iloc[0]
    assert it_gap["intervals"] == 24


def test_dashboard_tables_have_expected_columns() -> None:
    _write_processed()
    build.build_metrics()
    windows = build.read_metric("hour_windows_monthly")
    assert {"area", "month", "window", "intervals", "price_eur_mwh", "zero_or_negative"} <= set(
        windows.columns
    )
    assert set(windows["window"]) <= {"gas_peak", "solar", "other"}
    profile = build.read_metric("daily_profile_seasonal")
    assert {"area", "year", "season", "local_hour"} <= set(profile.columns)
    bins = build.read_metric("gas_influence_wind_solar")
    assert {"area", "year", "wind_solar_bin", "influenced_share"} <= set(bins.columns)
    assert not build.read_metric("mix_classes_monthly").empty
