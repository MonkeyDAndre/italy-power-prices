import pandas as pd

from italy_power.metrics import common


def test_to_hourly_averages_quarter_hours() -> None:
    ts = pd.date_range("2025-10-01 00:00", periods=8, freq="15min", tz="UTC")
    df = pd.DataFrame({"area": "IT_NORD", "timestamp": ts, "price": [1, 2, 3, 4, 10, 10, 10, 10.0]})
    out = common.to_hourly(df, "price", ["area"])
    assert list(out.columns) == ["area", "timestamp", "price"]
    assert out["price"].tolist() == [2.5, 10.0]
    assert out["timestamp"].tolist() == list(
        pd.date_range("2025-10-01", periods=2, freq="1h", tz="UTC")
    )


def test_add_local_time_uses_rome_time() -> None:
    df = pd.DataFrame(
        {"timestamp": pd.to_datetime(["2025-07-01 22:00", "2025-01-04 12:00"], utc=True)}
    )
    out = common.add_local_time(df)
    assert out["local_date"].tolist() == [pd.Timestamp("2025-07-02"), pd.Timestamp("2025-01-04")]
    assert out["local_hour"].tolist() == [0, 13]
    assert out["month"].tolist() == [pd.Timestamp("2025-07-01"), pd.Timestamp("2025-01-01")]
    assert out["weekend"].tolist() == [False, True]
    assert out["season"].tolist() == ["summer", "winter"]


def test_add_local_time_uses_each_area_time_zone() -> None:
    # 2025-07-01 21:30 UTC: 23:30 in Rome, already 00:30 of the next day in Athens
    ts = pd.Timestamp("2025-07-01 21:30", tz="UTC")
    df = pd.DataFrame({"area": ["IT", "ES", "GR"], "timestamp": [ts, ts, ts]})
    out = common.add_local_time(df)
    assert out["local_hour"].tolist() == [23, 23, 0]
    assert out["local_date"].tolist() == [
        pd.Timestamp("2025-07-01"),
        pd.Timestamp("2025-07-01"),
        pd.Timestamp("2025-07-02"),
    ]


def test_categories_are_disjoint() -> None:
    assert not (common.RENEWABLE & common.FOSSIL)
    assert not (common.RENEWABLE & common.STORAGE)
    assert not (common.FOSSIL & common.STORAGE)
    assert common.WIND <= common.RENEWABLE
    assert common.SOLAR in common.RENEWABLE
    assert common.GAS in common.FOSSIL
    assert common.BATTERY in common.STORAGE
