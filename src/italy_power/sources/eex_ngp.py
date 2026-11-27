"""EEX Neutral Gas Price TTF: daily index. The free file covers 60 days, so every run
archives the download and appends to a growing local history.

Restricted source: raw values are stored locally only and never committed or shown.
"""

from __future__ import annotations

import io
from datetime import date

import pandas as pd
import requests

from italy_power import config, paths, storage
from italy_power.http import download

FOLDER = "eex_ngp"
COLUMNS = ["date", "ttf_eur_mwh", "volume_mwh", "trades"]


def parse_ngp_csv(content: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(content), sep=";", encoding="utf-8-sig")
    df = df.loc[:, ~df.columns.str.startswith("Unnamed")]
    value_col = next(c for c in df.columns if c.startswith("Index Value"))
    volume_col = next(c for c in df.columns if c.startswith("Index Volume"))
    return pd.DataFrame(
        {
            "date": pd.to_datetime(df["Delivery date"]),
            "ttf_eur_mwh": pd.to_numeric(df[value_col], errors="coerce"),
            "volume_mwh": pd.to_numeric(df[volume_col], errors="coerce"),
            "trades": pd.to_numeric(df["Number of trades"], errors="coerce"),
        }
    ).dropna(subset=["ttf_eur_mwh"])


def merge_history(history: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    frames = [f[COLUMNS] for f in (history, new) if not f.empty]
    return (
        pd.concat(frames, ignore_index=True)
        .drop_duplicates("date", keep="last")
        .sort_values("date")
        .reset_index(drop=True)
    )


def fetch(today: date, session: requests.Session | None = None) -> pd.DataFrame:
    folder = paths.raw_dir() / FOLDER
    content = download(config.EEX_NGP_TTF_URL, session)
    downloads = folder / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    (downloads / f"{today.isoformat()}.csv").write_bytes(content)
    history_path = folder / "ttf_ngp_history.parquet"
    history = pd.read_parquet(history_path) if history_path.exists() else pd.DataFrame()
    merged = merge_history(history, parse_ngp_csv(content))
    storage.write_parquet(merged, history_path)
    return merged
