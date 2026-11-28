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


def test_monthly_cost_means_srmc_and_takes_majority_source() -> None:
    cost = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-29", "2024-01-30", "2024-01-31", "2024-02-01"]),
            "srmc_eur_mwh": [110.0, 100.0, 110.0, 90.0],
            "gas_source": ["worldbank_monthly", "eex_ngp", "worldbank_monthly", "eex_ngp"],
        }
    )
    out = gas_cost.monthly_cost(cost)
    assert list(out.columns) == ["month", "srmc_eur_mwh", "gas_source", "days"]
    jan, feb = out.iloc[0], out.iloc[1]
    assert jan["month"] == pd.Timestamp("2024-01-01")
    assert jan["srmc_eur_mwh"] == pytest.approx((110 + 100 + 110) / 3)
    assert jan["gas_source"] == "worldbank_monthly"  # 2 of 3 days
    assert jan["days"] == 3
    assert feb["srmc_eur_mwh"] == pytest.approx(90.0)
    assert feb["gas_source"] == "eex_ngp"
    assert feb["days"] == 1
