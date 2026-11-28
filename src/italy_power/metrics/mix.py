"""Hourly generation mix and shares per area."""

from __future__ import annotations

import pandas as pd

from italy_power.metrics.common import (
    BATTERY,
    FOSSIL,
    GAS,
    RENEWABLE,
    SOLAR,
    STORAGE,
    WIND,
    to_hourly,
)


def _sum(wide: pd.DataFrame, types: frozenset[str] | set[str]) -> pd.Series:
    cols = [c for c in wide.columns if c in types]
    return wide[cols].sum(axis=1) if cols else pd.Series(0.0, index=wide.index)


def generation_mix(generation: pd.DataFrame, load: pd.DataFrame) -> pd.DataFrame:
    hourly = to_hourly(generation, "mw", ["area", "psr_type", "direction"])
    gen = hourly[hourly["direction"] == "generation"]
    wide = gen.pivot_table(
        index=["area", "timestamp"], columns="psr_type", values="mw", aggfunc="sum", fill_value=0.0
    )
    charge = hourly[(hourly["direction"] == "consumption") & (hourly["psr_type"] == BATTERY)]
    out = pd.DataFrame(index=wide.index)
    producing = [c for c in wide.columns if c not in STORAGE]
    out["total_generation_mw"] = wide[producing].sum(axis=1)
    out["solar_mw"] = _sum(wide, {SOLAR})
    out["wind_mw"] = _sum(wide, WIND)
    out["renewable_mw"] = _sum(wide, RENEWABLE)
    out["gas_mw"] = _sum(wide, {GAS})
    out["fossil_mw"] = _sum(wide, FOSSIL)
    out["battery_mw"] = _sum(wide, {BATTERY})
    out = out.reset_index()
    out = out.merge(
        charge[["area", "timestamp", "mw"]].rename(columns={"mw": "battery_charge_mw"}),
        on=["area", "timestamp"],
        how="left",
    )
    out["battery_charge_mw"] = out["battery_charge_mw"].fillna(0.0)
    started = hourly[(hourly["psr_type"] == BATTERY) & (hourly["direction"] == "generation")]
    first = started.groupby("area")["timestamp"].min()
    first_ts = out["area"].map(first)
    not_reported = first_ts.isna() | (out["timestamp"] < first_ts)
    out.loc[not_reported, ["battery_mw", "battery_charge_mw"]] = float("nan")
    total = out["total_generation_mw"].where(out["total_generation_mw"] > 0)
    out["solar_share"] = out["solar_mw"] / total
    out["wind_solar_share"] = (out["solar_mw"] + out["wind_mw"]) / total
    out["renewable_share"] = out["renewable_mw"] / total
    out["gas_share"] = out["gas_mw"] / total
    out["fossil_share"] = out["fossil_mw"] / total
    ld = to_hourly(load, "load_mw", ["area"])
    out = out.merge(ld, on=["area", "timestamp"], how="left")
    cols = [
        "area",
        "timestamp",
        "load_mw",
        "total_generation_mw",
        "solar_mw",
        "wind_mw",
        "renewable_mw",
        "gas_mw",
        "fossil_mw",
        "battery_mw",
        "battery_charge_mw",
        "solar_share",
        "wind_solar_share",
        "renewable_share",
        "gas_share",
        "fossil_share",
    ]
    return out[cols]
