"""ENTSO-E Transparency Platform connector: day-ahead prices, load and generation."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

import pandas as pd
from dotenv import load_dotenv
from entsoe import EntsoePandasClient
from entsoe.exceptions import NoMatchingDataError

from italy_power import config, storage
from italy_power.http import with_retries

SOURCE = "entsoe"


class EntsoeClientLike(Protocol):
    def query_day_ahead_prices(
        self, country_code: str, start: pd.Timestamp, end: pd.Timestamp
    ) -> pd.Series: ...

    def query_load(
        self, country_code: str, start: pd.Timestamp, end: pd.Timestamp
    ) -> pd.DataFrame: ...

    def query_generation(
        self, country_code: str, start: pd.Timestamp, end: pd.Timestamp
    ) -> pd.DataFrame: ...


@dataclass
class FetchSummary:
    fetched: int = 0
    skipped: int = 0
    no_data: int = 0
    failed: list[str] = field(default_factory=list)


def _redact(text: str) -> str:
    return re.sub(r"securityToken=[^&\s'\"]+", "securityToken=***", text)


def make_client() -> EntsoePandasClient:
    load_dotenv()
    key = os.environ.get("ENTSOE_API_KEY")
    if not key:
        raise RuntimeError("ENTSOE_API_KEY is not set (copy .env.example to .env)")
    return EntsoePandasClient(api_key=key)


def month_bounds(month: date) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(month.isoformat()).tz_localize(config.LOCAL_TZ)
    end = (pd.Timestamp(month.isoformat()) + pd.offsets.MonthBegin(1)).tz_localize(config.LOCAL_TZ)
    return start, end


def _series_frame(s: pd.Series, area: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    s = s[(s.index >= start) & (s.index < end)]  # the API includes the end timestamp
    return pd.DataFrame(
        {
            "timestamp": s.index.tz_convert("UTC"),
            "value": s.to_numpy(dtype=float),
            "area": area,
        }
    )


def _generation_frame(
    df: pd.DataFrame, area: str, start: pd.Timestamp, end: pd.Timestamp
) -> pd.DataFrame:
    df = df[(df.index >= start) & (df.index < end)]
    if isinstance(df.columns, pd.MultiIndex):
        tuples = [
            (psr, "consumption" if kind == "Actual Consumption" else "generation")
            for psr, kind in df.columns
        ]
    else:
        tuples = [(psr, "generation") for psr in df.columns]
    wide = df.copy()
    wide.columns = pd.MultiIndex.from_tuples(tuples, names=["psr_type", "direction"])
    wide.index = wide.index.tz_convert("UTC").rename("timestamp")
    stacked = wide.stack(["psr_type", "direction"], future_stack=True)  # noqa: PD013
    long = stacked.rename("value").reset_index()
    long["area"] = area
    return long.dropna(subset=["value"])[["timestamp", "psr_type", "direction", "value", "area"]]


_Query = Callable[[EntsoeClientLike, str, pd.Timestamp, pd.Timestamp], pd.DataFrame]

_QUERIES: dict[str, _Query] = {
    "day_ahead_prices": lambda c, a, s, e: _series_frame(
        c.query_day_ahead_prices(a, start=s, end=e), a, s, e
    ),
    "load": lambda c, a, s, e: _series_frame(
        c.query_load(a, start=s, end=e)["Actual Load"], a, s, e
    ),
    "generation": lambda c, a, s, e: _generation_frame(
        c.query_generation(a, start=s, end=e), a, s, e
    ),
}


def fetch_month(
    client: EntsoeClientLike, dataset: str, area: str, month: date
) -> pd.DataFrame | None:
    start, end = month_bounds(month)
    try:
        return with_retries(lambda: _QUERIES[dataset](client, area, start, end))
    except NoMatchingDataError:
        return None


def fetch_all(
    client: EntsoeClientLike,
    today: date,
    refresh: bool = False,
    datasets: tuple[config.EntsoeDataset, ...] = config.ENTSOE_DATASETS,
    start: date = config.START_DATE,
) -> FetchSummary:
    summary = FetchSummary()
    for ds in datasets:
        for area in ds.areas:
            for month in storage.month_starts(start, today):
                path = storage.raw_path(SOURCE, ds.name, area, month)
                if not storage.needs_fetch(path, month, today, refresh):
                    summary.skipped += 1
                    continue
                key = f"{ds.name}/{area}/{month:%Y-%m}"
                entry: dict[str, object] = {
                    "source": SOURCE,
                    "dataset": ds.name,
                    "area": area,
                    "month": f"{month:%Y-%m}",
                }
                try:
                    df = fetch_month(client, ds.name, area, month)
                except Exception as exc:
                    summary.failed.append(key)
                    storage.log_fetch({**entry, "status": "error", "detail": _redact(repr(exc))})
                    continue
                if df is None or df.empty:
                    summary.no_data += 1
                    storage.log_fetch({**entry, "status": "no_data"})
                    continue
                storage.write_parquet(df, path)
                summary.fetched += 1
                storage.log_fetch({**entry, "status": "ok", "rows": len(df)})
    return summary
