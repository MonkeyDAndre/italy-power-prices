import sys
from pathlib import Path

import pandas as pd
import pytest

from italy_power import paths, storage

APP_DIR = Path(__file__).resolve().parents[2] / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


@pytest.fixture
def metrics_fixture() -> Path:
    """Tiny metric tables for two days, IT + IT_NORD + ES."""
    ts = pd.date_range("2026-03-02", periods=48, freq="1h", tz="Europe/Rome").tz_convert("UTC")
    rows = []
    for area, base in (("IT", 100.0), ("IT_NORD", 90.0), ("ES", 40.0)):
        for i, t in enumerate(ts):
            rows.append(
                {"area": area, "timestamp": t, "price_eur_mwh": base + i % 24, "load_mw": 1000.0}
            )
    hourly = pd.DataFrame(rows)
    local = hourly["timestamp"].dt.tz_convert("Europe/Rome")
    flags = hourly.assign(
        local_date=local.dt.tz_localize(None).dt.normalize(),
        local_hour=local.dt.hour,
        month=pd.Timestamp("2026-03-01"),
        weekend=False,
        season="spring",
        srmc_eur_mwh=110.0,
        gas_source="eex_ngp",
    )
    flags["gap_eur_mwh"] = flags["price_eur_mwh"] - flags["srmc_eur_mwh"]
    flags["influenced"] = flags["gap_eur_mwh"] >= 0
    folder = paths.processed_dir() / "metrics"
    storage.write_parquet(hourly, folder / "prices_hourly.parquet")
    storage.write_parquet(flags, folder / "gas_influence_hourly.parquet")
    return folder
