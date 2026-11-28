import pandas as pd
import pytest

from italy_power.metrics import gas_influence

DAY = pd.Timestamp("2026-03-02")


def _prices(values, area="IT", start="2026-03-02 00:00"):
    ts = pd.date_range(start, periods=len(values), freq="1h", tz="Europe/Rome").tz_convert("UTC")
    return pd.DataFrame({"area": area, "timestamp": ts, "price_eur_mwh": values})


COST = pd.DataFrame({"date": [DAY], "srmc_eur_mwh": [100.0], "gas_source": ["eex_ngp"]})


def test_flag_intervals() -> None:
    out = gas_influence.flag_intervals(_prices([120.0, 90.0, 100.0]), COST)
    assert out["influenced"].tolist() == [True, False, True]
    assert out["gap_eur_mwh"].tolist() == [20.0, -10.0, 0.0]
    assert set(out["gas_source"]) == {"eex_ngp"}


def test_share_and_heatmap() -> None:
    flags = gas_influence.flag_intervals(_prices([120.0, 90.0, 110.0, 80.0]), COST)
    assert gas_influence.share(flags, ["area"])["influenced_share"].iloc[0] == pytest.approx(0.5)
    hm = gas_influence.heatmap(flags, "IT")
    assert hm.loc[pd.Timestamp("2026-03-01"), 0] == 1.0
    assert hm.loc[pd.Timestamp("2026-03-01"), 1] == 0.0


def test_gap_quantiles() -> None:
    flags = gas_influence.flag_intervals(_prices([100.0 + d for d in range(-50, 51, 10)]), COST)
    q = gas_influence.gap_quantiles(flags, ["area"]).iloc[0]
    assert q["q50"] == pytest.approx(0.0)


def test_share_by_wind_solar() -> None:
    flags = gas_influence.flag_intervals(_prices([120.0, 90.0]), COST)
    mix = flags[["area", "timestamp"]].assign(wind_solar_share=[0.05, 0.65])
    out = gas_influence.share_by_wind_solar(flags, mix)
    assert out["wind_solar_bin"].tolist() == [0.0, 0.6]
    assert out["influenced_share"].tolist() == [1.0, 0.0]


def test_sensitivity_scenarios() -> None:
    prices = _prices([85.0])
    gas = pd.DataFrame({"date": [DAY], "ttf_eur_mwh": [40.0], "gas_source": ["eex_ngp"]})
    carbon = pd.DataFrame({"date": [DAY], "eua_eur_t": [0.0], "carbon_source": ["eex_auction"]})
    monthly = pd.DataFrame({"month": [pd.Timestamp("2026-03-01")], "eur_mwh": [50.0]})
    out = gas_influence.sensitivity(prices, gas, carbon, monthly, ["area"]).set_index("scenario")
    # costs: eff 0.45 -> 90.9, 0.5 -> 82, 0.55 -> 74.7 ; monthly-only (50 EUR) -> 102
    assert out.loc["efficiency_45", "influenced_share"] == 0.0
    assert out.loc["efficiency_50", "influenced_share"] == 1.0
    assert out.loc["efficiency_55", "influenced_share"] == 1.0
    assert out.loc["monthly_gas_only", "influenced_share"] == 0.0


def _empty_prices() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "area": pd.Series([], dtype="object"),
            "timestamp": pd.Series([], dtype="datetime64[ns, UTC]"),
            "price_eur_mwh": pd.Series([], dtype="float64"),
        }
    )


def test_empty_input() -> None:
    flags = gas_influence.flag_intervals(_empty_prices(), COST)
    assert flags.empty
    assert "influenced" in flags.columns
    out = gas_influence.share(flags, ["area"])
    assert out.empty
    assert list(out.columns) == ["area", "intervals", "influenced_share"]


def test_gap_monthly_counts_intervals_and_quantiles() -> None:
    flags = gas_influence.flag_intervals(_prices([100.0 + d for d in range(-50, 51, 10)]), COST)
    out = gas_influence.gap_monthly(flags)
    assert list(out.columns) == ["area", "month", "intervals", "q10", "q25", "q50", "q75", "q90"]
    row = out.iloc[0]
    assert row["month"] == pd.Timestamp("2026-03-01")
    assert row["intervals"] == 11
    assert row["q50"] == pytest.approx(0.0)
    assert row["q10"] == pytest.approx(-40.0)
