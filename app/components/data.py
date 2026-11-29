"""Read-only access to the metric tables (DuckDB views over Parquet) and the reports."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from italy_power import config, paths
from italy_power.metrics.build import METRIC_TABLES


def local_time(column: str = "timestamp") -> str:
    """SQL for the local wall-clock time of `column`, in each row's area time zone."""
    cases = " ".join(f"WHEN '{a}' THEN '{tz}'" for a, tz in config.AREA_TZ.items())
    return f"timezone(CASE area {cases} ELSE '{config.LOCAL_TZ}' END, {column})"


LOCAL_TIME = local_time()


def metrics_dir() -> Path:
    return paths.processed_dir() / "metrics"


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for name in METRIC_TABLES:
        path = metrics_dir() / f"{name}.parquet"
        if path.exists():
            con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path.as_posix()}')")
    return con


def query(sql: str, params: list[object] | None = None) -> pd.DataFrame:
    con = connect()
    try:
        return con.execute(sql, params or []).df()
    finally:
        con.close()


def available_areas() -> list[str]:
    found = set(query("SELECT DISTINCT area FROM prices_hourly")["area"])
    order = [config.ITALY, *config.ITALIAN_ZONES, *config.NEIGHBOURS]
    return [a for a in order if a in found]


def countries(table: str = "prices_hourly") -> list[str]:
    """Italy as a single national aggregate plus every neighbour that `table` has data for.

    Bidding zones are left out on purpose: comparisons are between countries.
    """
    found = set(query(f"SELECT DISTINCT area FROM {table}")["area"])
    return [a for a in (config.ITALY, *config.NEIGHBOURS) if a in found]


def date_range() -> tuple[date, date]:
    out = query("SELECT min(local_date) AS lo, max(local_date) AS hi FROM gas_influence_hourly")
    return out["lo"].iloc[0].date(), out["hi"].iloc[0].date()


def _read_json(name: str) -> Any:
    path = paths.reports_dir() / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def load_quality() -> dict[str, Any]:
    return _read_json("quality.json") or {}
