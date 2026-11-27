"""EEX EU ETS primary auction results: clearing price per auction (EUR/tCO2).

Restricted source: raw values are stored locally only and never committed or shown.
"""

from __future__ import annotations

import io
import zipfile
from datetime import date
from pathlib import PurePosixPath

import pandas as pd
import requests

from italy_power import config, paths, storage
from italy_power.http import download

FOLDER = "eex_auctions"


def parse_auction_report(content: bytes) -> pd.DataFrame:
    raw = pd.read_excel(io.BytesIO(content), header=None)
    header_row = next(
        i for i in range(len(raw)) if "Auction Name" in raw.iloc[i].astype(str).tolist()
    )
    df = raw.iloc[header_row + 1 :].copy()
    df.columns = raw.iloc[header_row].astype(str).tolist()
    price_col = next(c for c in df.columns if c.startswith("Auction Price"))
    if "Status" in df.columns:
        df = df[df["Status"].astype(str).str.strip().str.lower().eq("successful")]
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df["Date"]),
            "auction": df["Auction Name"].astype(str),
            "price_eur_t": pd.to_numeric(df[price_col], errors="coerce"),
        }
    )
    return out.dropna(subset=["date", "price_eur_t"]).reset_index(drop=True)


def _archive_reports(content: bytes, years: set[int]) -> list[pd.DataFrame]:
    frames = []
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        for name in z.namelist():
            # Match on the file name only: the archive folder name spans "2012-2025".
            base = PurePosixPath(name).name
            if base.lower().endswith(".xlsx") and any(f"-{y}-" in base for y in years):
                frames.append(parse_auction_report(z.read(name)))
    return frames


def fetch(
    today: date, refresh: bool = False, session: requests.Session | None = None
) -> pd.DataFrame:
    folder = paths.raw_dir() / FOLDER
    archive_cache = folder / "archive_2012_2025.parquet"
    first_year = config.START_DATE.year - 1  # December of the previous year seeds carry-forward
    if refresh or not archive_cache.exists():
        frames = _archive_reports(
            download(config.EEX_AUCTIONS_ARCHIVE_URL, session), set(range(first_year, 2026))
        )
        storage.write_parquet(pd.concat(frames, ignore_index=True), archive_cache)
    current = [
        parse_auction_report(download(config.EEX_AUCTIONS_YEAR_URL.format(year=y), session))
        for y in range(2026, today.year + 1)
    ]
    df = (
        pd.concat([pd.read_parquet(archive_cache), *current], ignore_index=True)
        .drop_duplicates(["date", "auction"], keep="last")
        .sort_values("date")
        .reset_index(drop=True)
    )
    df = df[df["date"] >= pd.Timestamp(f"{first_year}-12-01")]
    storage.write_parquet(df, folder / "auctions.parquet")
    return df
