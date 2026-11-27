from datetime import date

import pandas as pd

from italy_power.timeutils import add_resolution, hours_in_local_day, local_day_bounds


def test_dst_days_have_23_and_25_hours() -> None:
    assert hours_in_local_day(date(2025, 3, 30)) == 23
    assert hours_in_local_day(date(2025, 10, 26)) == 25
    assert hours_in_local_day(date(2025, 6, 1)) == 24


def test_local_day_bounds_are_local_midnights() -> None:
    start, end = local_day_bounds(date(2025, 10, 26))
    assert start == pd.Timestamp("2025-10-26 00:00", tz="Europe/Rome")
    assert end == pd.Timestamp("2025-10-27 00:00", tz="Europe/Rome")


def test_add_resolution_detects_switch_to_15_minutes() -> None:
    hourly = pd.date_range("2025-09-30 00:00", "2025-09-30 23:00", freq="1h", tz="Europe/Rome")
    quarter = pd.date_range("2025-10-01 00:00", "2025-10-01 23:45", freq="15min", tz="Europe/Rome")
    ts = hourly.append(quarter).tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "area": "IT_NORD", "value": 1.0})

    out = add_resolution(df, ["area"])

    local_day = out["timestamp"].dt.tz_convert("Europe/Rome").dt.date
    assert set(out.loc[local_day == date(2025, 9, 30), "resolution_minutes"]) == {60}
    assert set(out.loc[local_day == date(2025, 10, 1), "resolution_minutes"]) == {15}


def test_add_resolution_is_per_group() -> None:
    ts60 = pd.date_range("2025-06-01", periods=24, freq="1h", tz="UTC")
    ts15 = pd.date_range("2025-06-01", periods=96, freq="15min", tz="UTC")
    df = pd.concat(
        [
            pd.DataFrame({"timestamp": ts60, "area": "A", "value": 1.0}),
            pd.DataFrame({"timestamp": ts15, "area": "B", "value": 1.0}),
        ]
    )
    out = add_resolution(df, ["area"])
    assert out.groupby("area")["resolution_minutes"].max().to_dict() == {"A": 60, "B": 15}
