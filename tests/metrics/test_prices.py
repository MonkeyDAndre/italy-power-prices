import numpy as np
import pandas as pd
import pytest

from italy_power import config
from italy_power.metrics import common, prices


def _frame(areas, values, column, *, ts="2025-06-01 10:00", res=60, periods=1, freq="1h"):
    stamps = pd.date_range(ts, periods=periods, freq=freq, tz="UTC")
    rows = [
        {"area": a, "timestamp": t, "resolution_minutes": res, column: v}
        for a, v in zip(areas, values, strict=True)
        for t in stamps
    ]
    return pd.DataFrame(rows)


ZONES = list(config.ITALIAN_ZONES)
PRICES = [10.0 * (i + 1) for i in range(7)]
LOADS = [100.0 * (i + 1) for i in range(7)]


def test_national_price_is_load_weighted() -> None:
    p = _frame(ZONES, PRICES, "price_eur_mwh")
    load = _frame(ZONES, LOADS, "load_mw")
    out = prices.national_price(p, load)
    expected = np.dot(PRICES, LOADS) / sum(LOADS)
    assert out["area"].tolist() == ["IT"]
    assert out["price_eur_mwh"].iloc[0] == pytest.approx(expected)
    assert out["load_mw"].iloc[0] == pytest.approx(sum(LOADS))


def test_national_price_drops_incomplete_intervals() -> None:
    p = _frame(ZONES[:-1], PRICES[:-1], "price_eur_mwh")
    load = _frame(ZONES, LOADS, "load_mw")
    assert prices.national_price(p, load).empty


def test_national_price_quarter_hour_uses_only_15_minute_rows() -> None:
    p = pd.concat(
        [
            _frame(ZONES, PRICES, "price_eur_mwh", ts="2025-09-30 10:00", res=60),
            _frame(
                ZONES,
                PRICES,
                "price_eur_mwh",
                ts="2025-10-01 10:00",
                res=15,
                periods=4,
                freq="15min",
            ),
        ]
    )
    load = _frame(ZONES, LOADS, "load_mw", ts="2025-09-30 10:00", res=15, periods=200, freq="15min")
    out = prices.national_price(p, load, resolution=15)
    assert len(out) == 4
    assert out["timestamp"].min() == pd.Timestamp("2025-10-01 10:00", tz="UTC")


def test_hourly_prices_adds_italy_and_keeps_neighbours() -> None:
    p = pd.concat(
        [
            _frame(ZONES, PRICES, "price_eur_mwh"),
            _frame(["ES", "FR"], [40.0, 60.0], "price_eur_mwh"),
        ]
    )
    load = pd.concat([_frame(ZONES, LOADS, "load_mw"), _frame(["ES"], [500.0], "load_mw")])
    out = prices.hourly_prices(p, load)
    assert set(out["area"]) == {*ZONES, "IT", "ES", "FR"}
    by_area = out.set_index("area")
    assert by_area.loc["ES", "load_mw"] == 500.0
    assert np.isnan(by_area.loc["FR", "load_mw"])


def test_average_price_weighted_and_fallback() -> None:
    df = pd.DataFrame(
        {
            "area": ["A", "A", "B", "B"],
            "price_eur_mwh": [10.0, 20.0, 10.0, 20.0],
            "load_mw": [100.0, 300.0, np.nan, np.nan],
        }
    )
    out = prices.average_price(df, ["area"]).set_index("area")["price_eur_mwh"]
    assert out["A"] == pytest.approx(17.5)
    assert out["B"] == pytest.approx(15.0)


def test_price_features() -> None:
    ts = pd.date_range("2025-06-01 00:00", periods=24, freq="1h", tz="Europe/Rome").tz_convert(
        "UTC"
    )
    values = [50.0] * 24
    values[11], values[12], values[13] = -5.0, 0.0, 5.0
    df = common.add_local_time(
        pd.DataFrame({"area": "IT", "timestamp": ts, "price_eur_mwh": values})
    )
    out = prices.price_features(df, ["area"]).iloc[0]
    assert out["intervals"] == 24
    assert out["zero_or_negative"] == 2
    assert out["negative"] == 1
    assert out["midday_price"] == pytest.approx(0.0)


def test_quarter_hour_prices_zones_and_italy_from_15_minute_rows() -> None:
    hourly = _frame(ZONES, PRICES, "price_eur_mwh", ts="2025-09-30 10:00", res=60)
    quarter = _frame(
        [*ZONES, "ES"],
        [*PRICES, 70.0],
        "price_eur_mwh",
        ts="2025-10-01 10:00",
        res=15,
        periods=4,
        freq="15min",
    )
    load = _frame(ZONES, LOADS, "load_mw", ts="2025-10-01 10:00", res=15, periods=4, freq="15min")
    load = load[~((load["area"] == "IT_SARD") & (load["timestamp"].dt.minute == 45))]
    out = prices.quarter_hour_prices(pd.concat([hourly, quarter]), load)
    assert set(out["area"]) == {*ZONES, "IT"}  # no neighbours, no hourly rows
    assert out["timestamp"].min() == pd.Timestamp("2025-10-01 10:00", tz="UTC")
    zones = out[out["area"] != "IT"]
    assert len(zones) == 7 * 4
    assert zones["load_mw"].isna().sum() == 1  # zonal rows kept even without load
    italy = out[out["area"] == "IT"].set_index("timestamp")
    assert len(italy) == 3  # the quarter-hour without IT_SARD load is dropped
    assert italy["price_eur_mwh"].iloc[0] == pytest.approx(np.dot(PRICES, LOADS) / sum(LOADS))
