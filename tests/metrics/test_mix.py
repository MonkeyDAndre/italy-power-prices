import pandas as pd
import pytest

from italy_power.metrics import mix

TS = pd.Timestamp("2025-06-01 10:00", tz="UTC")


def _gen(rows):
    return pd.DataFrame(
        [
            {
                "area": "IT",
                "timestamp": TS,
                "resolution_minutes": 60,
                "psr_type": t,
                "direction": d,
                "mw": v,
            }
            for t, d, v in rows
        ]
    )


def test_generation_mix_shares_exclude_storage() -> None:
    gen = _gen(
        [
            ("Solar", "generation", 300.0),
            ("Wind Onshore", "generation", 100.0),
            ("Fossil Gas", "generation", 400.0),
            ("Hydro Pumped Storage", "generation", 50.0),
            ("Energy storage", "generation", 20.0),
            ("Energy storage", "consumption", 30.0),
        ]
    )
    load = pd.DataFrame(
        {"area": ["IT"], "timestamp": [TS], "resolution_minutes": [60], "load_mw": [1000.0]}
    )
    row = mix.generation_mix(gen, load).iloc[0]
    assert row["total_generation_mw"] == pytest.approx(800.0)
    assert row["solar_share"] == pytest.approx(0.375)
    assert row["wind_solar_share"] == pytest.approx(0.5)
    assert row["renewable_share"] == pytest.approx(0.5)
    assert row["gas_share"] == pytest.approx(0.5)
    assert row["fossil_share"] == pytest.approx(0.5)
    assert row["battery_mw"] == pytest.approx(20.0)
    assert row["battery_charge_mw"] == pytest.approx(30.0)
    assert row["load_mw"] == pytest.approx(1000.0)


def test_generation_mix_missing_types_are_zero() -> None:
    gen = _gen([("Fossil Gas", "generation", 400.0)])
    load = pd.DataFrame(
        {"area": ["IT"], "timestamp": [TS], "resolution_minutes": [60], "load_mw": [400.0]}
    )
    row = mix.generation_mix(gen, load).iloc[0]
    assert row["solar_mw"] == 0.0
    assert row["battery_mw"] == 0.0
    assert row["gas_share"] == pytest.approx(1.0)
