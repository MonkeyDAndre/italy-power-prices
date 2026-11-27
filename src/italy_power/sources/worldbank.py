"""World Bank Pink Sheet: monthly 'Natural gas, Europe' price (TTF-based), USD/MMBtu."""

from __future__ import annotations

import io

import pandas as pd
import requests

from italy_power import config, paths, storage
from italy_power.http import download

SERIES = "Natural gas, Europe"
SHEET = "Monthly Prices"


def parse_monthly_prices(content: bytes, series: str = SERIES) -> pd.DataFrame:
    raw = pd.read_excel(io.BytesIO(content), sheet_name=SHEET, header=None)
    header_row = int(raw.index[raw.iloc[:, 1].astype(str).str.startswith("Crude oil")][0])
    names = raw.iloc[header_row].tolist()
    col = names.index(series)
    unit = str(raw.iloc[header_row + 1, col]).lower()
    if "mmbtu" not in unit:
        raise ValueError(f"unexpected unit for {series!r}: {unit!r}")
    data = raw.iloc[header_row + 2 :, [0, col]].copy()
    data.columns = ["period", "usd_per_mmbtu"]
    data = data[data["period"].astype(str).str.fullmatch(r"\d{4}M\d{2}")]
    data["month"] = pd.to_datetime(data["period"].astype(str).str.replace("M", "-") + "-01")
    data["usd_per_mmbtu"] = pd.to_numeric(data["usd_per_mmbtu"], errors="coerce")
    return data.dropna(subset=["usd_per_mmbtu"])[["month", "usd_per_mmbtu"]].reset_index(drop=True)


def fetch(session: requests.Session | None = None) -> pd.DataFrame:
    content = download(config.WORLD_BANK_CMO_MONTHLY_URL, session)
    folder = paths.raw_dir() / "worldbank"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cmo_monthly.xlsx").write_bytes(content)
    df = parse_monthly_prices(content)
    storage.write_parquet(df, folder / "natural_gas_europe.parquet")
    return df
