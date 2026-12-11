"""Discard physically impossible values from the raw electricity data.

Sources occasionally publish values that cannot be real, such as 20.8 million MW of Swiss load
for one hour. Such a value is discarded and the interval is treated as missing, so one bad
point never stops the pipeline or distorts an average. Validation and the build both read the
raw data through `read_clean_raw`, so they see exactly the same rows; every discarded value is
listed in `reports/discarded_values.csv`.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from italy_power import config, storage

LOG_COLUMNS = [
    "dataset",
    "area",
    "timestamp",
    "psr_type",
    "direction",
    "value",
    "low",
    "high",
]


def split_out_of_range(
    df: pd.DataFrame, dataset: str, area: str, low: float, high: float
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (rows within [low, high], discarded rows annotated with dataset, area and range)."""
    bad = (df["value"] < low) | (df["value"] > high)
    discarded = df[bad].assign(dataset=dataset, area=area, low=low, high=high)
    return df[~bad].reset_index(drop=True), discarded.reset_index(drop=True)


def read_clean_raw(dataset: str, area: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Raw ENTSO-E data of one area with out-of-range values removed, and the removed rows."""
    df = storage.read_raw("entsoe", dataset, area)
    if df.empty:
        return df, pd.DataFrame(columns=LOG_COLUMNS)
    low, high = config.VALUE_RANGES[dataset]
    return split_out_of_range(df, dataset, area, low, high)


def write_discarded_log(frames: Iterable[pd.DataFrame], path: Path) -> None:
    """Write every discarded value to a CSV file (header only when nothing was discarded)."""
    parts = [f for f in frames if not f.empty]
    log = (
        pd.concat(parts, ignore_index=True).reindex(columns=LOG_COLUMNS)
        if parts
        else pd.DataFrame(columns=LOG_COLUMNS)
    )
    if not log.empty:
        log["timestamp"] = pd.to_datetime(log["timestamp"], utc=True).map(lambda t: t.isoformat())
        log = log.sort_values(["dataset", "area", "timestamp"])
    path.parent.mkdir(parents=True, exist_ok=True)
    log.to_csv(path, index=False)
