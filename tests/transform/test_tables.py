from datetime import date

import pandas as pd

from italy_power import paths, storage
from italy_power.transform import tables


def _raw(dataset: str, area: str, start: str, periods: int, freq: str) -> None:
    ts = pd.date_range(start, periods=periods, freq=freq, tz="Europe/Rome").tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "value": 10.0, "area": area})
    storage.write_parquet(
        df, storage.raw_path("entsoe", dataset, area, date.fromisoformat(start[:10]))
    )


def test_prices_table_has_resolution_and_renamed_value() -> None:
    _raw("day_ahead_prices", "IT_NORD", "2025-09-30", 24, "1h")
    _raw("day_ahead_prices", "IT_NORD", "2025-10-01", 96, "15min")
    df = tables.build_table("day_ahead_prices")
    assert list(df.columns) == ["area", "timestamp", "resolution_minutes", "price_eur_mwh"]
    assert sorted(df["resolution_minutes"].unique()) == [15, 60]


def test_partitioned_by_utc_year_and_readable() -> None:
    _raw("load", "IT", "2024-12-31", 48, "1h")
    df = tables.build_table("load")
    written = tables.write_partitioned(df, "load")
    assert sorted(p.name for p in written) == ["2024.parquet", "2025.parquet"]
    assert (paths.processed_dir() / "load" / "2024.parquet").exists()
    back = tables.read_table("load")
    assert len(back) == 48
    assert str(back["timestamp"].dt.tz) == "UTC"


def test_build_electricity_respects_skip() -> None:
    _raw("load", "IT", "2025-01-01", 24, "1h")
    _raw("day_ahead_prices", "IT_NORD", "2025-01-01", 24, "1h")
    rows = tables.build_electricity(skip={"day_ahead_prices"})
    assert rows == {"load": 24, "generation": 0}
    assert not (paths.processed_dir() / "prices").exists()


def test_write_partitioned_removes_stale_year_partitions() -> None:
    folder = paths.processed_dir() / "load"
    folder.mkdir(parents=True)
    (folder / "2019.parquet").write_bytes(b"stale")
    (folder / "notes.txt").write_text("keep", encoding="utf-8")
    _raw("load", "IT", "2025-01-01", 24, "1h")
    tables.write_partitioned(tables.build_table("load"), "load")
    assert not (folder / "2019.parquet").exists()
    assert (folder / "2025.parquet").exists()
    assert (folder / "notes.txt").exists()


def test_build_table_drops_values_outside_the_physical_range() -> None:
    ts = pd.date_range("2026-12-03 21:00", periods=4, freq="1h", tz="UTC")
    df = pd.DataFrame(
        {"timestamp": ts, "value": [9_900.0, 9_067.0, 20_836_580.0, 5_555.0], "area": "CH"}
    )
    storage.write_parquet(df, storage.raw_path("entsoe", "load", "CH", date(2026, 12, 1)))
    out = tables.build_table("load")
    assert out["load_mw"].tolist() == [9_900.0, 9_067.0, 5_555.0]
