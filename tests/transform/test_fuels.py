from datetime import date

import pandas as pd
import pytest

from italy_power.transform import fuels


def test_worldbank_monthly_eur_conversion() -> None:
    wb = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "usd_per_mmbtu": [10.0]})
    fx = pd.DataFrame(
        {"date": pd.to_datetime(["2026-10-01", "2026-10-31"]), "usd_per_eur": [1.0, 1.2]}
    )
    out = fuels.worldbank_monthly_eur(wb, fx)
    assert out["eur_mwh"].iloc[0] == pytest.approx(10.0 / 0.293071 / 1.1)


def test_gas_daily_priority_and_missing() -> None:
    ngp = pd.DataFrame(
        {"date": pd.to_datetime(["2026-10-30", "2026-10-31"]), "ttf_eur_mwh": [40.0, 41.0]}
    )
    monthly = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "eur_mwh": [35.0]})
    out = fuels.build_gas_daily(ngp, monthly, date(2026, 10, 29), date(2026, 11, 1))
    assert out["gas_source"].tolist() == ["worldbank_monthly", "eex_ngp", "eex_ngp", "missing"]
    assert out["ttf_eur_mwh"].iloc[:3].tolist() == [35.0, 40.0, 41.0]
    assert pd.isna(out["ttf_eur_mwh"].iloc[3])


def test_carbon_daily_mean_and_carry_forward() -> None:
    auctions = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-02", "2026-11-02", "2026-11-04"]),
            "auction": ["DE", "EU", "EU"],
            "price_eur_t": [80.0, 82.0, 84.0],
        }
    )
    out = fuels.build_carbon_daily(auctions, date(2026, 11, 2), date(2026, 11, 5))
    assert out["eua_eur_t"].tolist() == [81.0, 81.0, 84.0, 84.0]
    assert out["carbon_source"].tolist() == [
        "eex_auction",
        "eex_auction_carried_forward",
        "eex_auction",
        "eex_auction_carried_forward",
    ]
