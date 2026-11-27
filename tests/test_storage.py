import json
from datetime import date

import pandas as pd

from italy_power import paths, storage


def test_month_starts_inclusive_across_years() -> None:
    assert storage.month_starts(date(2024, 11, 15), date(2025, 2, 1)) == [
        date(2024, 11, 1),
        date(2024, 12, 1),
        date(2025, 1, 1),
        date(2025, 2, 1),
    ]


def test_raw_path_layout() -> None:
    p = storage.raw_path("entsoe", "load", "IT_NORD", date(2025, 3, 1))
    assert p == paths.raw_dir() / "entsoe" / "load" / "IT_NORD" / "2025-03.parquet"


def test_needs_fetch_rules(tmp_path) -> None:
    existing = tmp_path / "x.parquet"
    existing.write_bytes(b"x")
    today = date(2026, 11, 28)
    assert storage.needs_fetch(tmp_path / "missing.parquet", date(2024, 1, 1), today)
    assert not storage.needs_fetch(existing, date(2024, 1, 1), today)
    assert storage.needs_fetch(existing, date(2024, 1, 1), today, refresh=True)
    assert storage.needs_fetch(existing, date(2026, 11, 1), today)  # current month
    assert storage.needs_fetch(existing, date(2026, 10, 1), today)  # previous month (revisions)


def test_write_and_read_raw_roundtrip() -> None:
    ts = pd.date_range("2025-01-01", periods=3, freq="1h", tz="UTC")
    for month in (date(2025, 1, 1), date(2025, 2, 1)):
        df = pd.DataFrame({"timestamp": ts, "value": [1.0, 2.0, 3.0], "area": "IT_SUD"})
        storage.write_parquet(df, storage.raw_path("entsoe", "load", "IT_SUD", month))
    out = storage.read_raw("entsoe", "load", "IT_SUD")
    assert len(out) == 6
    assert str(out["timestamp"].dt.tz) == "UTC"
    assert storage.read_raw("entsoe", "load", "NOPE").empty


def test_log_fetch_appends_json_lines() -> None:
    storage.log_fetch({"source": "entsoe", "status": "ok"})
    storage.log_fetch({"source": "ecb", "status": "no_data"})
    lines = (paths.raw_dir() / "fetch_log.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["source"] for line in lines] == ["entsoe", "ecb"]
    assert "logged_at" in json.loads(lines[0])
