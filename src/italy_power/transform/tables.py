"""Processed electricity tables: harmonised, with resolution, partitioned by UTC year."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from italy_power import cleaning, config, paths, storage
from italy_power.timeutils import add_resolution

TABLES: dict[str, tuple[str, str]] = {
    "day_ahead_prices": ("prices", "price_eur_mwh"),
    "load": ("load", "load_mw"),
    "generation": ("generation", "mw"),
}


def build_table(dataset: str) -> pd.DataFrame:
    _, value_col = TABLES[dataset]
    ds = next(d for d in config.ENTSOE_DATASETS if d.name == dataset)
    # Values outside the physical range are dropped: the interval becomes missing.
    frames = [cleaning.read_clean_raw(dataset, area)[0] for area in ds.areas]
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    groups = ["area", "psr_type", "direction"] if dataset == "generation" else ["area"]
    df = add_resolution(df, groups).rename(columns={"value": value_col})
    extra = ["psr_type", "direction"] if dataset == "generation" else []
    cols = ["area", "timestamp", "resolution_minutes", *extra, value_col]
    return df[cols].sort_values(["area", *extra, "timestamp"]).reset_index(drop=True)


def write_partitioned(df: pd.DataFrame, table: str) -> list[Path]:
    folder = paths.processed_dir() / table
    written = []
    for year, part in df.groupby(df["timestamp"].dt.year):
        path = folder / f"{year}.parquet"
        storage.write_parquet(part.reset_index(drop=True), path)
        written.append(path)
    for old in folder.glob("*.parquet"):  # partitions left by earlier builds
        if old not in written:
            old.unlink()
    return written


def read_table(table: str) -> pd.DataFrame:
    files = sorted((paths.processed_dir() / table).glob("*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def build_electricity(skip: set[str]) -> dict[str, int]:
    rows: dict[str, int] = {}
    for dataset, (table, _) in TABLES.items():
        if dataset in skip:
            continue
        df = build_table(dataset)
        if not df.empty:
            write_partitioned(df, table)
        rows[table] = len(df)
    return rows
