"""Prices in gas-dependent and solar hours: fixed windows (Ember) and mix-based classes."""

from __future__ import annotations

import numpy as np
import pandas as pd

GAS_PEAK_HOURS = frozenset(range(0, 6)) | frozenset(range(17, 23))
SOLAR_HOURS = frozenset(range(7, 16))
MIX_THRESHOLD = 0.20


def classify_fixed(df: pd.DataFrame) -> pd.DataFrame:
    hour = df["local_hour"]
    window = np.select(
        [hour.isin(GAS_PEAK_HOURS), hour.isin(SOLAR_HOURS)], ["gas_peak", "solar"], default="other"
    )
    return df.assign(window=window)


def classify_by_mix(df: pd.DataFrame, mix: pd.DataFrame) -> pd.DataFrame:
    out = df.merge(
        mix[["area", "timestamp", "gas_share", "solar_share"]],
        on=["area", "timestamp"],
        how="inner",
    )
    return out.assign(
        gas_dependent=out["gas_share"] > MIX_THRESHOLD,
        solar_rich=out["solar_share"] > MIX_THRESHOLD,
    )


def window_prices(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    work = df.assign(zero_or_negative=df["price_eur_mwh"] <= 0)
    return work.groupby([*by, "window"], as_index=False).agg(
        intervals=("price_eur_mwh", "size"),
        price_eur_mwh=("price_eur_mwh", "mean"),
        zero_or_negative=("zero_or_negative", "sum"),
    )


def mix_class_prices(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    frames = []
    for mix_class in ("gas_dependent", "solar_rich"):
        sub = df[df[mix_class]]
        agg = sub.groupby(by, as_index=False).agg(
            intervals=("price_eur_mwh", "size"), price_eur_mwh=("price_eur_mwh", "mean")
        )
        frames.append(agg.assign(mix_class=mix_class))
    return pd.concat(frames, ignore_index=True)[[*by, "mix_class", "intervals", "price_eur_mwh"]]
