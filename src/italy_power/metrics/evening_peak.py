"""Evening peak: fossil and battery shares of demand, daily profiles, evening ramp."""

from __future__ import annotations

import pandas as pd

from italy_power.metrics.common import add_local_time

EVENING_HOUR = 19
TROUGH_HOURS = range(10, 17)
PEAK_HOURS = range(16, 23)
PROFILE_COLUMNS = [
    "load_mw",
    "solar_mw",
    "wind_mw",
    "gas_mw",
    "fossil_mw",
    "battery_mw",
    "battery_charge_mw",
]


def evening_peak_daily(mix: pd.DataFrame) -> pd.DataFrame:
    df = add_local_time(mix)
    df = df[df["local_hour"] == EVENING_HOUR]
    return df[["area", "local_date", "month", "load_mw", "fossil_mw", "battery_mw"]].reset_index(
        drop=True
    )


def evening_summary(daily: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    daily = daily.assign(
        battery_load=daily["load_mw"].where(daily["battery_mw"].notna()),
    )
    agg = daily.groupby(by, as_index=False).agg(
        days=("local_date", "nunique"),
        load=("load_mw", "sum"),
        fossil=("fossil_mw", "sum"),
        battery=("battery_mw", "sum"),
        battery_load=("battery_load", "sum"),
        battery_mean=("battery_mw", "mean"),
    )
    agg["fossil_share_of_demand"] = agg["fossil"] / agg["load"]
    agg["battery_share_of_demand"] = agg["battery"] / agg["battery_load"].where(
        agg["battery_load"] > 0
    )
    agg["battery_gw"] = agg["battery_mean"] / 1000
    no_battery = agg["battery_mean"].isna()
    agg.loc[no_battery, ["battery_share_of_demand", "battery_gw"]] = float("nan")
    return agg[[*by, "days", "fossil_share_of_demand", "battery_share_of_demand", "battery_gw"]]


def daily_profile(mix: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    df = add_local_time(mix)
    return df.groupby([*by, "local_hour"], as_index=False)[PROFILE_COLUMNS].mean()


def evening_ramp(mix: pd.DataFrame) -> pd.DataFrame:
    df = add_local_time(mix)
    df["net_load_mw"] = df["load_mw"] - df["solar_mw"] - df["wind_mw"]
    rows = []
    for (area, day), g in df.groupby(["area", "local_date"]):
        trough = g[g["local_hour"].isin(TROUGH_HOURS)]
        peak = g[g["local_hour"].isin(PEAK_HOURS)]
        # Skip days where either window has no net load at all (missing load or generation).
        if trough["net_load_mw"].isna().all() or peak["net_load_mw"].isna().all():
            continue
        t = trough.loc[trough["net_load_mw"].idxmin()]
        p = peak.loc[peak["net_load_mw"].idxmax()]
        hours = max(1, int(p["local_hour"]) - int(t["local_hour"]))
        rows.append(
            {
                "area": area,
                "local_date": day,
                "trough_mw": t["net_load_mw"],
                "peak_mw": p["net_load_mw"],
                "ramp_mw_per_hour": (p["net_load_mw"] - t["net_load_mw"]) / hours,
            }
        )
    return pd.DataFrame(
        rows, columns=["area", "local_date", "trough_mw", "peak_mw", "ramp_mw_per_hour"]
    )
