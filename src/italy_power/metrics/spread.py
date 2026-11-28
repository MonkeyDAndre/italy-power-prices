"""Daily price spread (Ember's storage analysis) and an upper-bound battery arbitrage value."""

from __future__ import annotations

import numpy as np
import pandas as pd

from italy_power.metrics.common import add_local_time

TOP_N = 7
MIN_HOURS = 20
ROUND_TRIP = 0.85
DURATIONS = (2, 4)
MACSE_CYCLES = 200


def _day_values(prices: np.ndarray) -> dict[str, float]:
    s = np.sort(prices)
    out = {"spread_eur_mwh": float(s[-TOP_N:].mean() - s[:TOP_N].mean())}
    for d in DURATIONS:
        out[f"arbitrage_{d}h_eur_mw"] = float(ROUND_TRIP * s[-d:].sum() - s[:d].sum())
    return out


def daily_spread(prices: pd.DataFrame) -> pd.DataFrame:
    df = add_local_time(prices)
    rows = []
    for (area, day, month), g in df.groupby(["area", "local_date", "month"]):
        values = g["price_eur_mwh"].dropna().to_numpy()
        if len(values) < MIN_HOURS:
            continue
        rows.append(
            {
                "area": area,
                "local_date": day,
                "month": month,
                "hours": len(values),
                **_day_values(values),
            }
        )
    cols = [
        "area",
        "local_date",
        "month",
        "hours",
        "spread_eur_mwh",
        *[f"arbitrage_{d}h_eur_mw" for d in DURATIONS],
    ]
    return pd.DataFrame(rows, columns=cols)


def profitable_days(daily: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    work = daily.copy()
    aggs: dict[str, tuple[str, str]] = {"days": ("local_date", "nunique")}
    for d in DURATIONS:
        col = f"arbitrage_{d}h_eur_mw"
        work[f"profitable_{d}h"] = work[col] > 0
        work[f"positive_{d}h"] = work[col].clip(lower=0)
        aggs[f"profitable_{d}h"] = (f"profitable_{d}h", "sum")
        aggs[f"annual_value_{d}h_eur_mw"] = (f"positive_{d}h", "sum")
    return work.groupby(by, as_index=False).agg(**aggs)


def with_solar_share(daily: pd.DataFrame, mix: pd.DataFrame) -> pd.DataFrame:
    m = add_local_time(mix)
    share = m.groupby(["area", "local_date"], as_index=False)[
        ["solar_mw", "total_generation_mw"]
    ].sum()
    share["solar_share_daily"] = share["solar_mw"] / share["total_generation_mw"].where(
        share["total_generation_mw"] > 0
    )
    return daily.merge(
        share[["area", "local_date", "solar_share_daily"]], on=["area", "local_date"], how="left"
    )
