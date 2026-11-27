"""Raw data layout, monthly chunking, resume logic and Parquet IO."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from italy_power import paths


def month_starts(start: date, end: date) -> list[date]:
    """First day of every month from `start`'s month to `end`'s month, inclusive."""
    months: list[date] = []
    current = date(start.year, start.month, 1)
    while current <= end:
        months.append(current)
        current = date(current.year + current.month // 12, current.month % 12 + 1, 1)
    return months


def raw_path(source: str, dataset: str, area: str, month: date) -> Path:
    return paths.raw_dir() / source / dataset / area / f"{month:%Y-%m}.parquet"


def needs_fetch(path: Path, month: date, today: date, refresh: bool = False) -> bool:
    """Fetch when missing, when asked, or for the current and previous month (still revised)."""
    if refresh or not path.exists():
        return True
    months_ago = (today.year - month.year) * 12 + (today.month - month.month)
    return months_ago <= 1


def write_parquet(df: pd.DataFrame, path: Path) -> None:
    """Write atomically: a crash never leaves a half-written file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)


def read_raw(source: str, dataset: str, area: str) -> pd.DataFrame:
    files = sorted((paths.raw_dir() / source / dataset / area).glob("*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def log_fetch(entry: dict[str, object]) -> None:
    log = paths.raw_dir() / "fetch_log.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    record = {"logged_at": datetime.now(UTC).isoformat(timespec="seconds"), **entry}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, default=str) + "\n")
