"""Prices: Italian national load-weighted price, hourly/15-min tables, averages, features."""

from __future__ import annotations

import pandas as pd

from italy_power import config
from italy_power.metrics.common import to_hourly

MIDDAY_HOURS = (11, 12, 13)
_COLUMNS = ["area", "timestamp", "price_eur_mwh", "load_mw"]


def _zonal(
    prices: pd.DataFrame, load: pd.DataFrame, resolution: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    zones = list(config.ITALIAN_ZONES)
    p = prices[prices["area"].isin(zones)]
    ld = load[load["area"].isin(zones)]
    if resolution == 60:
        return to_hourly(p, "price_eur_mwh", ["area"]), to_hourly(ld, "load_mw", ["area"])
    p = p[p["resolution_minutes"] == resolution][["area", "timestamp", "price_eur_mwh"]]
    ld = ld[ld["resolution_minutes"] == resolution][["area", "timestamp", "load_mw"]]
    return p, ld


def national_price(prices: pd.DataFrame, load: pd.DataFrame, resolution: int = 60) -> pd.DataFrame:
    """Load-weighted average of the seven zonal prices; only intervals where all zones report."""
    p, ld = _zonal(prices, load, resolution)
    merged = p.merge(ld, on=["area", "timestamp"], how="inner")
    merged["weighted"] = merged["price_eur_mwh"] * merged["load_mw"]
    agg = merged.groupby("timestamp", as_index=False).agg(
        weighted=("weighted", "sum"), load_mw=("load_mw", "sum"), zones=("area", "nunique")
    )
    agg = agg[agg["zones"] == len(config.ITALIAN_ZONES)]
    agg["price_eur_mwh"] = agg["weighted"] / agg["load_mw"]
    return agg.assign(area=config.ITALY)[_COLUMNS].reset_index(drop=True)


def hourly_prices(prices: pd.DataFrame, load: pd.DataFrame) -> pd.DataFrame:
    p = to_hourly(prices, "price_eur_mwh", ["area"])
    ld = to_hourly(load, "load_mw", ["area"])
    areas = p.merge(ld, on=["area", "timestamp"], how="left")
    national = national_price(prices, load, resolution=60)
    return pd.concat([areas[_COLUMNS], national], ignore_index=True)


def quarter_hour_prices(prices: pd.DataFrame, load: pd.DataFrame) -> pd.DataFrame:
    p, ld = _zonal(prices, load, 15)
    zones = p.merge(ld, on=["area", "timestamp"], how="left")
    national = national_price(prices, load, resolution=15)
    return pd.concat([zones[_COLUMNS], national], ignore_index=True)


def average_price(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Load-weighted mean price per group where load exists, else simple mean.

    Load-weighted mean price is Ember's stated method for multi-zone countries; Ember's
    published monthly averages match simple means more closely (see methodology, R7/R8).
    """
    has_load = df["load_mw"].notna()
    work = df.assign(
        weighted=(df["price_eur_mwh"] * df["load_mw"]).where(has_load),
        weight=df["load_mw"].where(has_load),
    )
    agg = work.groupby(by, as_index=False).agg(
        weighted=("weighted", "sum"), weight=("weight", "sum"), simple=("price_eur_mwh", "mean")
    )
    weighted_mean = agg["weighted"] / agg["weight"].where(agg["weight"] > 0)
    agg["price_eur_mwh"] = weighted_mean.fillna(agg["simple"])
    return agg[[*by, "price_eur_mwh"]]


def price_features(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    work = df.assign(
        zero_or_negative=df["price_eur_mwh"] <= 0,
        negative=df["price_eur_mwh"] < 0,
        midday=df["price_eur_mwh"].where(df["local_hour"].isin(MIDDAY_HOURS)),
    )
    return work.groupby(by, as_index=False).agg(
        intervals=("price_eur_mwh", "size"),
        zero_or_negative=("zero_or_negative", "sum"),
        negative=("negative", "sum"),
        midday_price=("midday", "mean"),
    )
