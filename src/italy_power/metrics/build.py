"""Build the metric tables used by the dashboard and the replication report."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from italy_power import paths, storage
from italy_power.metrics import evening_peak, gas_influence, hours, mix, prices, spread
from italy_power.metrics.common import add_local_time
from italy_power.metrics.gas_cost import gas_power_cost, monthly_cost
from italy_power.transform import tables
from italy_power.transform.fuels import worldbank_monthly_eur

METRIC_TABLES: tuple[str, ...] = (
    "prices_hourly",
    "prices_15min",
    "mix_hourly",
    "gas_cost_monthly",
    "gas_gap_monthly",
    "gas_influence_hourly",
    "gas_influence_15min",
    "gas_influence_sensitivity",
    "daily_spread",
    "evening_peak_daily",
    "evening_ramp_daily",
    "hour_windows_monthly",
    "mix_classes_monthly",
    "gas_influence_wind_solar",
    "daily_profile_seasonal",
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
    "influenced",
    "gas_source",
]
# Per-interval gas power cost and gap are not published: with per-day values a reader could
# recover the restricted EEX gas and carbon prices. Only monthly aggregates are written; the
# daily values stay in data/interim/ (inputs) for local analysis.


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
    full_flags_h = gas_influence.flag_intervals(hourly, cost)
    gap = gas_influence.gap_monthly(full_flags_h)
    flags_h = full_flags_h[_FLAG_COLUMNS]
    flags_q = gas_influence.flag_intervals(quarter, cost)[_FLAG_COLUMNS]
    sens = gas_influence.sensitivity(
        hourly, gas, carbon, worldbank_monthly_eur(wb, fx), ["area", "month"]
    )
    daily = spread.with_solar_share(spread.daily_spread(hourly), mix_h)
    local_hourly = add_local_time(hourly)
    windows = hours.window_prices(hours.classify_fixed(local_hourly), ["area", "month"])
    mix_classes = hours.mix_class_prices(
        hours.classify_by_mix(local_hourly, mix_h), ["area", "month"]
    )
    flags_y = flags_h.assign(year=flags_h["month"].dt.year)
    wind_solar = pd.concat(
        [
            gas_influence.share_by_wind_solar(g, mix_h).assign(year=year)
            for year, g in flags_y.groupby("year")
        ],
        ignore_index=True,
    )
    mix_local = add_local_time(mix_h)
    profile = evening_peak.daily_profile(
        mix_h.assign(year=mix_local["local_date"].dt.year), ["area", "year", "season"]
    )

    out = {
        "prices_hourly": hourly,
        "prices_15min": quarter,
        "mix_hourly": mix_h,
        "gas_cost_monthly": monthly_cost(cost),
        "gas_gap_monthly": gap,
        "gas_influence_hourly": flags_h,
        "gas_influence_15min": flags_q,
        "gas_influence_sensitivity": sens,
        "daily_spread": daily,
        "evening_peak_daily": evening_peak.evening_peak_daily(mix_h),
        "evening_ramp_daily": evening_peak.evening_ramp(mix_h),
        "hour_windows_monthly": windows,
        "mix_classes_monthly": mix_classes,
        "gas_influence_wind_solar": wind_solar,
        "daily_profile_seasonal": profile,
    }
    for name, df in out.items():
        storage.write_parquet(df.reset_index(drop=True), _metrics_dir() / f"{name}.parquet")
    # Daily gas power cost: local analysis only (git-ignored), never published.
    storage.write_parquet(cost, paths.interim_dir() / "gas_cost_daily.parquet")
    return {name: len(df) for name, df in out.items()}
