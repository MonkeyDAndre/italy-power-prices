import pandas as pd
import pytest

from italy_power.metrics import spread


def _day(values, area="IT", day="2025-06-02"):
    ts = pd.date_range(f"{day} 00:00", periods=len(values), freq="1h", tz="Europe/Rome").tz_convert(
        "UTC"
    )
    return pd.DataFrame({"area": area, "timestamp": ts, "price_eur_mwh": values})


def test_daily_spread_top_and_bottom_seven() -> None:
    out = spread.daily_spread(_day([float(v) for v in range(1, 25)])).iloc[0]
    assert out["spread_eur_mwh"] == pytest.approx(21.0 - 4.0)
    assert out["arbitrage_2h_eur_mw"] == pytest.approx(0.85 * (24 + 23) - (1 + 2))
    assert out["arbitrage_4h_eur_mw"] == pytest.approx(0.85 * (24 + 23 + 22 + 21) - (1 + 2 + 3 + 4))


def test_short_days_are_skipped() -> None:
    assert spread.daily_spread(_day([10.0] * 12)).empty


def test_profitable_days() -> None:
    daily = pd.concat(
        [
            spread.daily_spread(_day([float(v) for v in range(1, 25)], day="2025-06-02")),
            spread.daily_spread(_day([50.0] * 24, day="2025-06-03")),
        ]
    )
    out = spread.profitable_days(daily, ["area"]).iloc[0]
    assert out["days"] == 2
    assert out["profitable_2h"] == 1
    assert out["annual_value_2h_eur_mw"] == pytest.approx(0.85 * 47 - 3)


def test_with_solar_share() -> None:
    daily = spread.daily_spread(_day([float(v) for v in range(1, 25)]))
    ts = _day([0.0] * 24)["timestamp"]
    mix = pd.DataFrame(
        {"area": "IT", "timestamp": ts, "solar_mw": 100.0, "total_generation_mw": 400.0}
    )
    out = spread.with_solar_share(daily, mix)
    assert out["solar_share_daily"].iloc[0] == pytest.approx(0.25)
