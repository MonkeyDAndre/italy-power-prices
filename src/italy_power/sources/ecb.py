"""ECB euro foreign exchange reference rate: USD per EUR, daily."""

from __future__ import annotations

import io

import pandas as pd
import requests

from italy_power import config, paths, storage
from italy_power.http import download


def parse_rates(content: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(content), usecols=["TIME_PERIOD", "OBS_VALUE"])
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df["TIME_PERIOD"]),
            "usd_per_eur": pd.to_numeric(df["OBS_VALUE"], errors="coerce"),
        }
    )
    return out.dropna().reset_index(drop=True)


def fetch(session: requests.Session | None = None) -> pd.DataFrame:
    url = config.ECB_USD_EUR_URL.format(start=f"{config.START_DATE.year - 1}-12-01")
    df = parse_rates(download(url, session))
    storage.write_parquet(df, paths.raw_dir() / "ecb" / "usd_eur.parquet")
    return df
