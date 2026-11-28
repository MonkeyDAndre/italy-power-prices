import pandas as pd
import pytest

from italy_power.metrics import evening_peak


def _mix_day(area="IT"):
    ts = pd.date_range("2025-09-02 00:00", periods=24, freq="1h", tz="Europe/Rome").tz_convert(
        "UTC"
    )
    hours = range(24)
    return pd.DataFrame(
        {
            "area": area,
            "timestamp": ts,
            "load_mw": [1000.0] * 24,
            "solar_mw": [500.0 if 10 <= h <= 16 else 0.0 for h in hours],
            "wind_mw": [0.0] * 24,
            "gas_mw": [400.0] * 24,
            "fossil_mw": [520.0 if h == 19 else 400.0 for h in hours],
            "battery_mw": [30.0 if h == 19 else 0.0 for h in hours],
            "battery_charge_mw": [20.0 if h == 13 else 0.0 for h in hours],
        }
    )


def test_evening_peak_daily_and_summary() -> None:
    daily = evening_peak.evening_peak_daily(_mix_day())
    assert len(daily) == 1
    out = evening_peak.evening_summary(daily, ["area"]).iloc[0]
    assert out["fossil_share_of_demand"] == pytest.approx(0.52)
    assert out["battery_share_of_demand"] == pytest.approx(0.03)
    assert out["battery_gw"] == pytest.approx(0.03)


def test_daily_profile_means_by_hour() -> None:
    prof = evening_peak.daily_profile(_mix_day(), ["area"]).set_index("local_hour")
    assert prof.loc[13, "battery_charge_mw"] == 20.0
    assert prof.loc[12, "solar_mw"] == 500.0


def test_evening_ramp() -> None:
    ramp = evening_peak.evening_ramp(_mix_day()).iloc[0]
    # net load: 500 during 10-16, 1000 otherwise; trough at 10 (first min),
    # peak at 17 (first max in 16-22)
    assert ramp["trough_mw"] == 500.0
    assert ramp["peak_mw"] == 1000.0
    assert ramp["ramp_mw_per_hour"] == pytest.approx(500.0 / 7)


def test_evening_summary_battery_nan_when_not_reported() -> None:
    mix_day = _mix_day()
    mix_day["battery_mw"] = float("nan")
    daily = evening_peak.evening_peak_daily(mix_day)
    out = evening_peak.evening_summary(daily, ["area"]).iloc[0]
    assert pd.isna(out["battery_share_of_demand"])
    assert pd.isna(out["battery_gw"])
    assert out["fossil_share_of_demand"] == pytest.approx(0.52)


def test_evening_summary_battery_share_uses_reported_days_only() -> None:
    daily = pd.DataFrame(
        {
            "area": "IT",
            "local_date": pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-04"]),
            "load_mw": [1000.0, 2000.0, 3000.0, 4000.0],
            "fossil_mw": [500.0] * 4,
            "battery_mw": [float("nan"), float("nan"), 30.0, 60.0],
        }
    )
    out = evening_peak.evening_summary(daily, ["area"]).iloc[0]
    assert out["battery_share_of_demand"] == pytest.approx(90.0 / 7000.0)
    assert out["fossil_share_of_demand"] == pytest.approx(2000.0 / 10000.0)


def test_evening_ramp_skips_day_with_all_nan_net_load_in_a_window() -> None:
    good = _mix_day()
    bad = _mix_day()
    bad["timestamp"] = pd.date_range(
        "2025-09-03 00:00", periods=24, freq="1h", tz="Europe/Rome"
    ).tz_convert("UTC")
    hour = bad["timestamp"].dt.tz_convert("Europe/Rome").dt.hour
    bad.loc[hour.between(16, 22), "load_mw"] = float("nan")
    ramp = evening_peak.evening_ramp(pd.concat([good, bad], ignore_index=True))
    assert len(ramp) == 1
    assert ramp["local_date"].iloc[0] == pd.Timestamp("2025-09-02")
