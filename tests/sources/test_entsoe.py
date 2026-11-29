import json
import threading
from datetime import date

import pandas as pd
import pytest
import requests
from entsoe.exceptions import NoMatchingDataError

from italy_power import config, paths, storage
from italy_power.sources import entsoe


class FakeClient:
    """Mimics EntsoePandasClient output shapes, including the end-inclusive price series."""

    def __init__(self, no_data_areas: frozenset[str] = frozenset()) -> None:
        self.calls: list[tuple[str, str]] = []
        self.no_data_areas = no_data_areas

    def _check(self, name: str, area: str) -> None:
        self.calls.append((name, area))
        if area in self.no_data_areas:
            raise NoMatchingDataError()

    def query_day_ahead_prices(self, country_code, start, end):
        self._check("prices", country_code)
        idx = pd.date_range(start, end, freq="1h", inclusive="both")
        return pd.Series(50.0, index=idx)

    def query_load(self, country_code, start, end):
        self._check("load", country_code)
        idx = pd.date_range(start, end, freq="15min", inclusive="left")
        return pd.DataFrame({"Actual Load": 1000.0}, index=idx)

    def query_generation(self, country_code, start, end):
        self._check("generation", country_code)
        idx = pd.date_range(start, end, freq="15min", inclusive="left")
        cols = pd.MultiIndex.from_tuples(
            [
                ("Fossil Gas", "Actual Aggregated"),
                ("Energy storage", "Actual Aggregated"),
                ("Energy storage", "Actual Consumption"),
            ]
        )
        return pd.DataFrame(1.0, index=idx, columns=cols)


def test_month_bounds_are_local_midnights() -> None:
    start, end = entsoe.month_bounds(date(2025, 10, 1))
    assert start == pd.Timestamp("2025-10-01", tz="Europe/Rome")
    assert end == pd.Timestamp("2025-11-01", tz="Europe/Rome")


def test_prices_drop_end_timestamp_and_are_utc() -> None:
    df = entsoe.fetch_month(FakeClient(), "day_ahead_prices", "IT_NORD", date(2025, 6, 1))
    assert df is not None
    assert list(df.columns) == ["timestamp", "value", "area"]
    assert len(df) == 30 * 24
    assert str(df["timestamp"].dt.tz) == "UTC"
    assert df["timestamp"].max() < pd.Timestamp("2025-07-01", tz="Europe/Rome")


def test_generation_is_long_with_direction() -> None:
    df = entsoe.fetch_month(FakeClient(), "generation", "IT", date(2025, 6, 1))
    assert df is not None
    assert list(df.columns) == ["timestamp", "psr_type", "direction", "value", "area"]
    pairs = set(zip(df["psr_type"], df["direction"], strict=True))
    assert pairs == {
        ("Fossil Gas", "generation"),
        ("Energy storage", "generation"),
        ("Energy storage", "consumption"),
    }


def test_generation_flat_tuple_columns_are_unpacked() -> None:
    idx = pd.date_range("2025-06-01", "2025-06-02", freq="1h", inclusive="left", tz="Europe/Rome")
    labels = pd.Index([("Biomass", "Actual Aggregated"), "Biomass"], tupleize_cols=False)
    flat = pd.DataFrame(float("nan"), index=idx, columns=labels)
    flat.iloc[:12, 0] = 1.0  # first request returned tuple labels, second plain names
    flat.iloc[12:, 1] = 2.0
    assert not isinstance(flat.columns, pd.MultiIndex)
    start = pd.Timestamp("2025-06-01", tz="Europe/Rome")
    end = pd.Timestamp("2025-06-02", tz="Europe/Rome")
    df = entsoe._generation_frame(flat, "IT_SUD", start, end)
    assert set(df["psr_type"]) == {"Biomass"}
    assert set(df["direction"]) == {"generation"}
    assert len(df) == 24
    assert df["value"].sum() == 12 * 1.0 + 12 * 2.0


def test_no_matching_data_returns_none() -> None:
    client = FakeClient(no_data_areas=frozenset({"GR"}))
    assert entsoe.fetch_month(client, "day_ahead_prices", "GR", date(2025, 6, 1)) is None


def test_fetch_all_writes_files_and_resumes() -> None:
    datasets = (config.EntsoeDataset("load", ("IT_SUD",)),)
    client = FakeClient()
    today = date(2024, 3, 15)

    first = entsoe.fetch_all(client, today, datasets=datasets, start=date(2024, 1, 1))
    assert (first.fetched, first.skipped) == (3, 0)
    assert storage.raw_path("entsoe", "load", "IT_SUD", date(2024, 1, 1)).exists()

    second = entsoe.fetch_all(client, today, datasets=datasets, start=date(2024, 1, 1))
    assert (second.fetched, second.skipped) == (2, 1)  # Jan skipped; Feb and Mar re-fetched


def test_fetch_all_redacts_token_in_log() -> None:
    datasets = (config.EntsoeDataset("load", ("IT_SUD",)),)

    class Leaky(FakeClient):
        def query_load(self, country_code, start, end):
            raise ValueError(
                "401 Client Error for url: "
                "https://web-api.tp.entsoe.eu/api?securityToken=SECRET123&documentType=A65"
            )

    entsoe.fetch_all(Leaky(), date(2024, 1, 20), datasets=datasets, start=date(2024, 1, 1))
    log = (paths.raw_dir() / "fetch_log.jsonl").read_text(encoding="utf-8")
    assert "SECRET123" not in log
    assert "securityToken=***" in log


def test_fetch_all_records_failures_and_continues() -> None:
    datasets = (config.EntsoeDataset("load", ("IT_SUD", "IT_SICI")),)

    class Broken(FakeClient):
        def query_load(self, country_code, start, end):
            if country_code == "IT_SUD":
                raise ValueError("boom")
            return super().query_load(country_code, start, end)

    summary = entsoe.fetch_all(
        Broken(), date(2024, 1, 20), datasets=datasets, start=date(2024, 1, 1)
    )
    assert summary.failed == ["load/IT_SUD/2024-01"]
    assert summary.fetched == 1


def test_make_client_requires_token(monkeypatch) -> None:
    monkeypatch.delenv("ENTSOE_API_KEY", raising=False)
    monkeypatch.setattr(entsoe, "load_dotenv", lambda: None)
    with pytest.raises(RuntimeError, match="ENTSOE_API_KEY"):
        entsoe.make_client()


def test_fetch_all_concurrent_matches_sequential() -> None:
    datasets = (config.EntsoeDataset("load", ("IT_SUD", "IT_SICI")),)
    summary = entsoe.fetch_all(
        FakeClient(), date(2024, 3, 15), datasets=datasets, start=date(2024, 1, 1), workers=4
    )
    assert (summary.fetched, summary.skipped) == (6, 0)
    for area in ("IT_SUD", "IT_SICI"):
        for m in (1, 2, 3):
            assert storage.raw_path("entsoe", "load", area, date(2024, m, 1)).exists()
    lines = (paths.raw_dir() / "fetch_log.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 6
    assert all(json.loads(line)["status"] == "ok" for line in lines)


def test_fetch_all_concurrent_records_failures() -> None:
    datasets = (config.EntsoeDataset("load", ("IT_SUD", "IT_SICI")),)

    class Broken(FakeClient):
        def query_load(self, country_code, start, end):
            if country_code == "IT_SUD":
                raise ValueError("boom")
            return super().query_load(country_code, start, end)

    summary = entsoe.fetch_all(
        Broken(), date(2024, 1, 20), datasets=datasets, start=date(2024, 1, 1), workers=3
    )
    assert sorted(summary.failed) == ["load/IT_SUD/2024-01"]
    assert summary.fetched == 1
    lines = (paths.raw_dir() / "fetch_log.jsonl").read_text(encoding="utf-8").splitlines()
    errors = [json.loads(x) for x in lines if json.loads(x)["status"] == "error"]
    assert [e["area"] for e in errors] == ["IT_SUD"]
    assert storage.raw_path("entsoe", "load", "IT_SICI", date(2024, 1, 1)).exists()


def test_fetch_all_interrupt_cancels_pending_jobs() -> None:
    datasets = (config.EntsoeDataset("load", ("IT_SUD",)),)
    release = threading.Event()
    started: list[int] = []

    class Interrupted(FakeClient):
        def query_load(self, country_code, start, end):
            started.append(1)
            if len(started) == 1:
                raise KeyboardInterrupt
            # Later jobs block (bounded, so the test can never hang) until released.
            release.wait(timeout=2)
            return super().query_load(country_code, start, end)

    client = Interrupted()
    try:
        with pytest.raises(KeyboardInterrupt):
            entsoe.fetch_all(
                client, date(2026, 1, 20), datasets=datasets, start=date(2024, 1, 1), workers=1
            )
    finally:
        release.set()
    # 25 months queued: only the failing job plus at most one already dequeued may have started.
    assert len(started) <= 2


def test_fetch_all_asks_rate_limiter_before_every_request() -> None:
    datasets = (config.EntsoeDataset("load", ("IT_SUD",)),)

    class Counter:
        n = 0

        def acquire(self) -> None:
            Counter.n += 1

    summary = entsoe.fetch_all(
        FakeClient(),
        date(2024, 3, 15),
        datasets=datasets,
        start=date(2024, 1, 1),
        workers=3,
        limiter=Counter(),
    )
    assert summary.fetched == 3
    assert Counter.n == 3


def test_fetch_month_rate_limits_each_retry_attempt(monkeypatch) -> None:
    acquired: list[int] = []

    class Limiter:
        def acquire(self) -> None:
            acquired.append(1)

    class Flaky(FakeClient):
        def query_load(self, country_code, start, end):
            if len(self.calls) == 0:
                self.calls.append(("load", country_code))
                raise requests.ConnectionError()
            return super().query_load(country_code, start, end)

    monkeypatch.setattr("italy_power.http.time.sleep", lambda _: None)
    df = entsoe.fetch_month(Flaky(), "load", "IT_SUD", date(2024, 1, 1), limiter=Limiter())
    assert df is not None
    assert len(acquired) == 2
