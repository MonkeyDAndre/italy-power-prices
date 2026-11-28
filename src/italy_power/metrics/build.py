"""Build the metric tables used by the dashboard and the replication report."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from italy_power import paths, storage
from italy_power.metrics import evening_peak, gas_influence, mix, prices, spread
from italy_power.metrics.gas_cost import gas_power_cost
from italy_power.transform import tables
from italy_power.transform.fuels import worldbank_monthly_eur

METRIC_TABLES: tuple[str, ...] = (
    "prices_hourly",
    "prices_15min",
    "mix_hourly",
    "gas_cost_daily",
    "gas_influence_hourly",
    "gas_influence_15min",
    "gas_influence_sensitivity",
    "daily_spread",
    "evening_peak_daily",
    "evening_ramp_daily",
)
_FLAG_COLUMNS = [
    "area",
    "timestamp",
    "local_date",
    "local_hour",
    "month",
    "weekend",
    "season",
    "price_eur_mwh",
    "srmc_eur_mwh",
    "gap_eur_mwh",
    "influenced",
    "gas_source",
]


def _metrics_dir() -> Path:
    return paths.processed_dir() / "metrics"


def read_metric(name: str) -> pd.DataFrame:
    return pd.read_parquet(_metrics_dir() / f"{name}.parquet")


def build_metrics() -> dict[str, int]:
    price_t, load_t, gen_t = (tables.read_table(t) for t in ("prices", "load", "generation"))
    gas = pd.read_parquet(paths.interim_dir() / "gas_daily.parquet")
    carbon = pd.read_parquet(paths.interim_dir() / "carbon_daily.parquet")
    wb = pd.read_parquet(paths.raw_dir() / "worldbank" / "natural_gas_europe.parquet")
    fx = pd.read_parquet(paths.raw_dir() / "ecb" / "usd_eur.parquet")

    hourly = prices.hourly_prices(price_t, load_t)
    quarter = prices.quarter_hour_prices(price_t, load_t)
    mix_h = mix.generation_mix(gen_t, load_t)
    cost = gas_power_cost(gas, carbon)
    flags_h = gas_influence.flag_intervals(hourly, cost)[_FLAG_COLUMNS]
    flags_q = gas_influence.flag_intervals(quarter, cost)[_FLAG_COLUMNS]
    sens = gas_influence.sensitivity(
        hourly, gas, carbon, worldbank_monthly_eur(wb, fx), ["area", "month"]
    )
    daily = spread.with_solar_share(spread.daily_spread(hourly), mix_h)

    out = {
        "prices_hourly": hourly,
        "prices_15min": quarter,
        "mix_hourly": mix_h,
        "gas_cost_daily": cost,
        "gas_influence_hourly": flags_h,
        "gas_influence_15min": flags_q,
        "gas_influence_sensitivity": sens,
        "daily_spread": daily,
        "evening_peak_daily": evening_peak.evening_peak_daily(mix_h),
        "evening_ramp_daily": evening_peak.evening_ramp(mix_h),
    }
    for name, df in out.items():
        storage.write_parquet(df.reset_index(drop=True), _metrics_dir() / f"{name}.parquet")
    return {name: len(df) for name, df in out.items()}
