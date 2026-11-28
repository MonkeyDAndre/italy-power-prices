import pandas as pd
import pytest

from italy_power.metrics import common, hours


def _day(values):
    ts = pd.date_range("2025-06-02 00:00", periods=24, freq="1h", tz="Europe/Rome").tz_convert(
        "UTC"
    )
    return common.add_local_time(
        pd.DataFrame({"area": "IT", "timestamp": ts, "price_eur_mwh": values})
    )


def test_classify_fixed_windows() -> None:
    df = hours.classify_fixed(_day([1.0] * 24)).set_index("local_hour")["window"]
    assert [df[h] for h in (0, 5, 6, 7, 15, 16, 17, 22, 23)] == [
        "gas_peak",
        "gas_peak",
        "other",
        "solar",
        "solar",
        "other",
        "gas_peak",
        "gas_peak",
        "other",
    ]


def test_window_prices_simple_mean() -> None:
    values = [100.0 if (h < 6 or 17 <= h < 23) else 20.0 for h in range(24)]
    values[12] = -1.0
    out = hours.window_prices(hours.classify_fixed(_day(values)), ["area"]).set_index("window")
    assert out.loc["gas_peak", "price_eur_mwh"] == pytest.approx(100.0)
    assert out.loc["gas_peak", "intervals"] == 12
    assert out.loc["solar", "zero_or_negative"] == 1


def test_classify_by_mix_and_mix_class_prices() -> None:
    df = _day([50.0] * 24)
    mix = df[["area", "timestamp"]].assign(gas_share=0.1, solar_share=0.1)
    mix.loc[0, "gas_share"] = 0.6
    mix.loc[12, "solar_share"] = 0.5
    out = hours.mix_class_prices(hours.classify_by_mix(df, mix), ["area"]).set_index("mix_class")
    assert out.loc["gas_dependent", "intervals"] == 1
    assert out.loc["solar_rich", "intervals"] == 1


def test_zero_price_in_solar_hour_counts_as_zero_or_negative() -> None:
    values = [50.0] * 24
    values[12] = 0.0
    out = hours.window_prices(hours.classify_fixed(_day(values)), ["area"]).set_index("window")
    assert out.loc["solar", "zero_or_negative"] == 1


def test_same_hour_counts_in_both_mix_classes() -> None:
    df = _day([50.0] * 24)
    mix = df[["area", "timestamp"]].assign(gas_share=0.1, solar_share=0.1)
    mix.loc[12, "gas_share"] = 0.3
    mix.loc[12, "solar_share"] = 0.3
    out = hours.mix_class_prices(hours.classify_by_mix(df, mix), ["area"]).set_index("mix_class")
    assert out.loc["gas_dependent", "intervals"] == 1
    assert out.loc["solar_rich", "intervals"] == 1


def test_share_exactly_at_threshold_is_not_classified() -> None:
    df = _day([50.0] * 24)
    mix = df[["area", "timestamp"]].assign(gas_share=0.2, solar_share=0.2)
    out = hours.classify_by_mix(df, mix)
    assert not out["gas_dependent"].any()
    assert not out["solar_rich"].any()
