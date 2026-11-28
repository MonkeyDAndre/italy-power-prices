import json

import pandas as pd

from italy_power import paths, replication, storage


def _write_metric(name: str, df: pd.DataFrame) -> None:
    storage.write_parquet(df, paths.processed_dir() / "metrics" / f"{name}.parquet")


def test_benchmarks_cover_spec_table() -> None:
    ids = [b.id for b in replication.BENCHMARKS]
    assert ids == ["R1", "R2", "R3", "R4", "R5", "R6a", "R6b", "R7", "R8", "R9a", "R9b"]


def test_spread_benchmark_match_and_not_available() -> None:
    days = pd.date_range("2024-01-01", "2024-12-31", freq="D")
    _write_metric(
        "daily_spread",
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": days,
                "month": days.to_period("M").to_timestamp(),
                "hours": 24,
                "spread_eur_mwh": 47.0,
                "arbitrage_2h_eur_mw": 0.0,
                "arbitrage_4h_eur_mw": 0.0,
                "solar_share_daily": 0.2,
            }
        ),
    )
    assert replication.compute("R1") == 47.0
    assert replication.compute("R2") is None  # no 2025 rows


def test_run_replication_writes_report() -> None:
    days = pd.date_range("2024-01-01", "2024-12-31", freq="D")
    _write_metric(
        "daily_spread",
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": days,
                "month": days.to_period("M").to_timestamp(),
                "hours": 24,
                "spread_eur_mwh": 60.0,
                "arbitrage_2h_eur_mw": 0.0,
                "arbitrage_4h_eur_mw": 0.0,
                "solar_share_daily": 0.2,
            }
        ),
    )
    rows = {r["id"]: r for r in replication.run_replication()}
    assert rows["R1"]["status"] == "deviation"
    assert rows["R1"]["difference"] == 14.0
    assert rows["R3"]["status"] == "not_available"
    payload = json.loads((paths.reports_dir() / "replication.json").read_text(encoding="utf-8"))
    assert len(payload["results"]) == 11
