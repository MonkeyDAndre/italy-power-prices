"""Shared helpers for metrics: hourly aggregation, local time columns, generation groups."""

from __future__ import annotations

import pandas as pd

from italy_power import config

RENEWABLE = frozenset(
    {
        "Biomass",
        "Geothermal",
        "Hydro Run-of-river and pondage",
        "Hydro Water Reservoir",
        "Solar",
        "Wind Offshore",
        "Wind Onshore",
        "Other renewable",
        "Marine",
    }
)
FOSSIL = frozenset(
    {
        "Fossil Gas",
        "Fossil Hard coal",
        "Fossil Oil",
        "Fossil Coal-derived gas",
        "Fossil Brown coal/Lignite",
        "Fossil Oil shale",
        "Fossil Peat",
    }
)
STORAGE = frozenset({"Hydro Pumped Storage", "Energy storage"})
WIND = frozenset({"Wind Offshore", "Wind Onshore"})
SOLAR = "Solar"
GAS = "Fossil Gas"
BATTERY = "Energy storage"

SEASONS: dict[int, str] = {
    12: "winter",
    1: "winter",
    2: "winter",
    3: "spring",
    4: "spring",
    5: "spring",
    6: "summer",
    7: "summer",
    8: "summer",
    9: "autumn",
    10: "autumn",
    11: "autumn",
}


def to_hourly(df: pd.DataFrame, value_col: str, keys: list[str]) -> pd.DataFrame:
    """Average values within each UTC hour (Italian offsets are whole hours)."""
    hourly = df.assign(timestamp=df["timestamp"].dt.floor("h"))
    return hourly.groupby([*keys, "timestamp"], as_index=False)[value_col].mean()


def add_local_time(df: pd.DataFrame) -> pd.DataFrame:
    local = df["timestamp"].dt.tz_convert(config.LOCAL_TZ)
    local_date = local.dt.tz_localize(None).dt.normalize()
    return df.assign(
        local_date=local_date,
        local_hour=local.dt.hour,
        month=local_date.dt.to_period("M").dt.to_timestamp(),
        weekend=local.dt.dayofweek >= 5,
        season=local.dt.month.map(SEASONS),
    )
