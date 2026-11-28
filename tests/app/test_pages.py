from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from italy_power import paths, storage

APP = Path(__file__).resolve().parents[2] / "app"


def _extra_tables() -> None:
    folder = paths.processed_dir() / "metrics"
    days = pd.date_range("2026-03-02", periods=2, freq="D")
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": days,
                "month": pd.Timestamp("2026-03-01"),
                "hours": 24,
                "spread_eur_mwh": [40.0, 50.0],
                "arbitrage_2h_eur_mw": [10.0, 20.0],
                "arbitrage_4h_eur_mw": [15.0, 30.0],
                "solar_share_daily": [0.2, 0.3],
            }
        ),
        folder / "daily_spread.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": days,
                "month": pd.Timestamp("2026-03-01"),
                "load_mw": [30000.0, 31000.0],
                "fossil_mw": [15000.0, 15500.0],
                "battery_mw": [900.0, 1000.0],
            }
        ),
        folder / "evening_peak_daily.parquet",
    )


def test_home_renders(metrics_fixture) -> None:
    _extra_tables()
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    assert len(at.metric) == 4
