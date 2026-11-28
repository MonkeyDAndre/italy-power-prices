"""Short-run marginal cost of gas power (Ember method): fuel + carbon + variable O&M."""

from __future__ import annotations

import pandas as pd

EFFICIENCY = 0.5  # HHV basis
CARBON_INTENSITY_AT_50 = 0.37  # tCO2 per MWh of electricity at 50 % efficiency
VARIABLE_OM = 2.0  # EUR/MWh


def carbon_intensity(efficiency: float) -> float:
    return CARBON_INTENSITY_AT_50 * EFFICIENCY / efficiency


def gas_power_cost(
    gas: pd.DataFrame, carbon: pd.DataFrame, efficiency: float = EFFICIENCY
) -> pd.DataFrame:
    merged = gas.merge(carbon[["date", "eua_eur_t"]], on="date", how="inner")
    merged["srmc_eur_mwh"] = (
        merged["ttf_eur_mwh"] / efficiency
        + carbon_intensity(efficiency) * merged["eua_eur_t"]
        + VARIABLE_OM
    )
    out = merged.dropna(subset=["srmc_eur_mwh"])
    return out[["date", "srmc_eur_mwh", "gas_source"]].reset_index(drop=True)
