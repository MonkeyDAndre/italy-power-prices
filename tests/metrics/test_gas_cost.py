import pandas as pd
import pytest

from italy_power.metrics import gas_cost

GAS = pd.DataFrame(
    {
        "date": pd.to_datetime(["2026-03-02", "2026-03-03"]),
        "ttf_eur_mwh": [40.0, float("nan")],
        "gas_source": ["eex_ngp", "missing"],
    }
)
CARBON = pd.DataFrame(
    {
        "date": pd.to_datetime(["2026-03-02", "2026-03-03"]),
        "eua_eur_t": [80.0, 80.0],
        "carbon_source": ["eex_auction"] * 2,
    }
)


def test_gas_power_cost_ember_formula() -> None:
    out = gas_cost.gas_power_cost(GAS, CARBON)
    assert list(out.columns) == ["date", "srmc_eur_mwh", "gas_source"]
    assert len(out) == 1  # the day without a gas price is dropped
    assert out["srmc_eur_mwh"].iloc[0] == pytest.approx(40 / 0.5 + 0.37 * 80 + 2)


def test_efficiency_scales_fuel_and_carbon() -> None:
    out = gas_cost.gas_power_cost(GAS, CARBON, efficiency=0.45)
    assert out["srmc_eur_mwh"].iloc[0] == pytest.approx(40 / 0.45 + (0.185 / 0.45) * 80 + 2)
    assert gas_cost.carbon_intensity(0.5) == pytest.approx(0.37)
