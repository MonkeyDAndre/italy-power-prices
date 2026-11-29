"""ENTSO-E Transparency Platform connector: day-ahead prices, load and generation."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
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


class Limiter(Protocol):
    def acquire(self) -> None: ...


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
    # entsoe-py normally returns (type, kind) MultiIndex columns or plain type names. When a
    # query spans several API requests it can return a flat index that mixes both forms
    # (seen for IT_SUD 2024-12): labels are tuples or strings. Normalise each label, then
    # merge columns that now share a name, keeping the first non-null value per row.
    tuples = []
    for label in df.columns:
        psr, kind = label if isinstance(label, tuple) else (label, "Actual Aggregated")
        tuples.append((psr, "consumption" if kind == "Actual Consumption" else "generation"))
    wide = df.copy()
    wide.columns = pd.MultiIndex.from_tuples(tuples, names=["psr_type", "direction"])
    if wide.columns.has_duplicates:
        wide = wide.T.groupby(level=["psr_type", "direction"]).first().T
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
    client: EntsoeClientLike,
    dataset: str,
    area: str,
    month: date,
    limiter: Limiter | None = None,
) -> pd.DataFrame | None:
    start, end = month_bounds(month)

    def attempt() -> pd.DataFrame:
        if limiter is not None:
            limiter.acquire()  # every attempt, including retries, is a request
        return _QUERIES[dataset](client, area, start, end)

    try:
        return with_retries(attempt)
    except NoMatchingDataError:
        return None


def fetch_all(
    client: EntsoeClientLike,
    today: date,
    refresh: bool = False,
    datasets: tuple[config.EntsoeDataset, ...] = config.ENTSOE_DATASETS,
    start: date = config.START_DATE,
    *,
    workers: int = 1,
    limiter: Limiter | None = None,
) -> FetchSummary:
    summary = FetchSummary()
    jobs: list[tuple[str, str, date]] = []
    for ds in datasets:
        for area in ds.areas:
            for month in storage.month_starts(start, today):
                if storage.needs_fetch(
                    storage.raw_path(SOURCE, ds.name, area, month), month, today, refresh
                ):
                    jobs.append((ds.name, area, month))
                else:
                    summary.skipped += 1

    # Worker threads only run fetch_month (network + parsing); every file write and log
    # line happens in this thread as futures complete. The shared client is used from
    # several threads: requests sessions handle concurrent GETs.
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(fetch_month, client, *job, limiter): job for job in jobs}
        try:
            for future in as_completed(futures):
                name, area, month = futures.pop(future)
                key = f"{name}/{area}/{month:%Y-%m}"
                entry: dict[str, object] = {
                    "source": SOURCE,
                    "dataset": name,
                    "area": area,
                    "month": f"{month:%Y-%m}",
                }
                try:
                    df = future.result()
                except Exception as exc:
                    summary.failed.append(key)
                    storage.log_fetch({**entry, "status": "error", "detail": _redact(repr(exc))})
                    continue
                if df is None or df.empty:
                    summary.no_data += 1
                    storage.log_fetch({**entry, "status": "no_data"})
                    continue
                storage.write_parquet(df, storage.raw_path(SOURCE, name, area, month))
                summary.fetched += 1
                storage.log_fetch({**entry, "status": "ok", "rows": len(df)})
        except BaseException:
            # Ctrl+C or a fatal error: drop queued jobs instead of running them to the end.
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return summary
