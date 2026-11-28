"""Gas influence: share of intervals with price at or above the gas power cost, and extensions."""

from __future__ import annotations

import pandas as pd

from italy_power.metrics.common import add_local_time
from italy_power.metrics.gas_cost import EFFICIENCY, gas_power_cost

QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)


def flag_intervals(prices: pd.DataFrame, cost: pd.DataFrame) -> pd.DataFrame:
    df = add_local_time(prices)
    df = df.merge(cost.rename(columns={"date": "local_date"}), on="local_date", how="inner")
    df["gap_eur_mwh"] = df["price_eur_mwh"] - df["srmc_eur_mwh"]
    df["influenced"] = df["price_eur_mwh"] >= df["srmc_eur_mwh"]
    return df


def share(flags: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    return flags.groupby(by, as_index=False).agg(
        intervals=("influenced", "size"), influenced_share=("influenced", "mean")
    )


def heatmap(flags: pd.DataFrame, area: str) -> pd.DataFrame:
    sub = flags[flags["area"] == area]
    return sub.pivot_table(index="month", columns="local_hour", values="influenced", aggfunc="mean")


def gap_quantiles(
    flags: pd.DataFrame, by: list[str], quantiles: tuple[float, ...] = QUANTILES
) -> pd.DataFrame:
    q = flags.groupby(by)["gap_eur_mwh"].quantile(list(quantiles)).unstack()  # noqa: PD010
    q.columns = [f"q{round(c * 100)}" for c in q.columns]
    return q.reset_index()


def gap_monthly(flags: pd.DataFrame) -> pd.DataFrame:
    """Monthly distribution of `price - gas power cost` per area (published instead of the gaps)."""
    counts = flags.groupby(["area", "month"], as_index=False).agg(intervals=("gap_eur_mwh", "size"))
    return counts.merge(gap_quantiles(flags, ["area", "month"]), on=["area", "month"])


def share_by_wind_solar(flags: pd.DataFrame, mix: pd.DataFrame, bins: int = 10) -> pd.DataFrame:
    df = flags.merge(
        mix[["area", "timestamp", "wind_solar_share"]], on=["area", "timestamp"], how="inner"
    )
    df = df.dropna(subset=["wind_solar_share"])
    df["wind_solar_bin"] = (df["wind_solar_share"].clip(0, 0.9999) * bins).astype(int) / bins
    return share(df, ["area", "wind_solar_bin"])


def sensitivity(  # noqa: PLR0917
    prices: pd.DataFrame,
    gas: pd.DataFrame,
    carbon: pd.DataFrame,
    wb_monthly_gas: pd.DataFrame,
    by: list[str],
    efficiencies: tuple[float, ...] = (0.45, 0.5, 0.55),
) -> pd.DataFrame:
    frames = []
    for eff in efficiencies:
        flags = flag_intervals(prices, gas_power_cost(gas, carbon, efficiency=eff))
        frames.append(share(flags, by).assign(scenario=f"efficiency_{round(eff * 100)}"))
    monthly = gas[["date"]].assign(month=gas["date"].dt.to_period("M").dt.to_timestamp())
    monthly = monthly.merge(wb_monthly_gas, on="month", how="inner")
    monthly_gas = pd.DataFrame(
        {
            "date": monthly["date"],
            "ttf_eur_mwh": monthly["eur_mwh"],
            "gas_source": "worldbank_monthly",
        }
    )
    flags = flag_intervals(prices, gas_power_cost(monthly_gas, carbon, efficiency=EFFICIENCY))
    frames.append(share(flags, by).assign(scenario="monthly_gas_only"))
    out = pd.concat(frames, ignore_index=True)
    return out[["scenario", *by, "intervals", "influenced_share"]]
