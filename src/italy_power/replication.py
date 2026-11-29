"""Compare our results with figures published by Ember; write reports/replication.json."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

import pandas as pd

from italy_power import paths
from italy_power.metrics import evening_peak, gas_influence, prices
from italy_power.metrics.build import read_metric

STORAGE_REPORT = "Ember, Energy storage can help cut Italy's power prices (2026-11-26)"
EER_2026 = "Ember, European Electricity Review 2026, chapter 2"
SPAIN_2026 = "Ember, Renewables shield Spanish consumers from elevated gas prices (2026-06-16)"


@dataclass(frozen=True)
class Benchmark:
    id: str
    description: str
    ember_value: float
    unit: str
    tolerance: float
    source: str
    note: str


BENCHMARKS: tuple[Benchmark, ...] = (
    Benchmark(
        "R1",
        "Italy daily price spread, 2024",
        46,
        "EUR/MWh",
        3,
        STORAGE_REPORT,
        "Ember uses the Italian market operator's national price; "
        "we use ENTSO-E zonal prices, load-weighted",
    ),
    Benchmark("R2", "Italy daily price spread, 2025", 48, "EUR/MWh", 3, STORAGE_REPORT, "as R1"),
    Benchmark(
        "R3",
        "Italy midday price (11-14h), Sept 2025",
        14,
        "EUR/MWh",
        3,
        EER_2026,
        "the source value (14 EUR/MWh) is under verification; our Italian midday mean is far "
        "higher, and 14 EUR/MWh is close to the Spain and France September 2025 midday means",
    ),
    Benchmark(
        "R4",
        "Italy fossil share of evening-peak demand (19-20h), Sept 2025",
        52,
        "%",
        5,
        EER_2026,
        "share of demand assumed",
    ),
    Benchmark(
        "R5",
        "Italy battery discharge at evening peak (19-20h), Sept 2025",
        1.1,
        "GW",
        0.3,
        EER_2026,
        "",
    ),
    Benchmark(
        "R6a",
        "Italy battery share of evening-peak demand, H1 2025",
        1.3,
        "%",
        0.5,
        STORAGE_REPORT,
        "evening peak taken as 19-20h",
    ),
    Benchmark(
        "R6b",
        "Italy battery share of evening-peak demand, H1 2026",
        2.8,
        "%",
        0.5,
        STORAGE_REPORT,
        "evening peak taken as 19-20h",
    ),
    Benchmark("R7", "Italy average price, March 2026", 143, "EUR/MWh", 3, SPAIN_2026, ""),
    Benchmark("R8", "Spain average price, March 2026", 42, "EUR/MWh", 3, SPAIN_2026, ""),
    Benchmark(
        "R9a",
        "Italy gas-influenced hours, Jan-May 2026",
        75,
        "%",
        10,
        SPAIN_2026,
        "Ember uses national gas hubs and daily prices; we use TTF (daily from EEX NGP "
        "where collected, otherwise World Bank monthly)",
    ),
    Benchmark("R9b", "Spain gas-influenced hours, Jan-May 2026", 9, "%", 10, SPAIN_2026, "as R9a"),
)


def _between(df: pd.DataFrame, column: str, start: str, end: str) -> pd.DataFrame:
    return df[(df[column] >= pd.Timestamp(start)) & (df[column] < pd.Timestamp(end))]


def _safe(name: str) -> pd.DataFrame:
    try:
        return read_metric(name)
    except FileNotFoundError:
        return pd.DataFrame()


def _spread(year: int) -> float | None:
    d = _safe("daily_spread")
    if d.empty:
        return None
    d = _between(d[d["area"] == "IT"], "local_date", f"{year}-01-01", f"{year + 1}-01-01")
    return None if d.empty else float(d["spread_eur_mwh"].mean())


def _midday() -> float | None:
    h = _safe("prices_hourly")
    if h.empty:
        return None
    local = h["timestamp"].dt.tz_convert("Europe/Rome")
    sel = h[
        (h["area"] == "IT")
        & local.dt.hour.isin([11, 12, 13])
        & (local.dt.year == 2025)
        & (local.dt.month == 9)
    ]
    return None if sel.empty else float(sel["price_eur_mwh"].mean())


def _evening(start: str, end: str, column: str, scale: float) -> float | None:
    d = _safe("evening_peak_daily")
    if d.empty:
        return None
    d = _between(d[d["area"] == "IT"], "local_date", start, end)
    if d.empty:
        return None
    value = float(evening_peak.evening_summary(d, ["area"])[column].iloc[0] * scale)
    return None if math.isnan(value) else value


def _average(area: str, start: str, end: str) -> float | None:
    h = _safe("prices_hourly")
    if h.empty:
        return None
    local = h["timestamp"].dt.tz_convert("Europe/Rome").dt.tz_localize(None)
    sel = h[(h["area"] == area) & (local >= pd.Timestamp(start)) & (local < pd.Timestamp(end))]
    if sel.empty:
        return None
    return float(prices.average_price(sel, ["area"])["price_eur_mwh"].iloc[0])


def _influence(area: str) -> float | None:
    f = _safe("gas_influence_hourly")
    if f.empty:
        return None
    sel = _between(f[f["area"] == area], "local_date", "2026-01-01", "2026-06-01")
    if sel.empty:
        return None
    return float(gas_influence.share(sel, ["area"])["influenced_share"].iloc[0] * 100)


_COMPUTE: dict[str, Callable[[], float | None]] = {
    "R1": lambda: _spread(2024),
    "R2": lambda: _spread(2025),
    "R3": _midday,
    "R4": lambda: _evening("2025-09-01", "2025-10-01", "fossil_share_of_demand", 100),
    "R5": lambda: _evening("2025-09-01", "2025-10-01", "battery_gw", 1),
    "R6a": lambda: _evening("2025-01-01", "2025-07-01", "battery_share_of_demand", 100),
    "R6b": lambda: _evening("2026-01-01", "2026-07-01", "battery_share_of_demand", 100),
    "R7": lambda: _average("IT", "2026-03-01", "2026-04-01"),
    "R8": lambda: _average("ES", "2026-03-01", "2026-04-01"),
    "R9a": lambda: _influence("IT"),
    "R9b": lambda: _influence("ES"),
}


def compute(benchmark_id: str) -> float | None:
    return _COMPUTE[benchmark_id]()


def run_replication() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for b in BENCHMARKS:
        value = compute(b.id)
        if value is None or math.isnan(value):
            value = None
            status, diff = "not_available", None
        else:
            diff = round(value - b.ember_value, 3)
            status = "match" if abs(diff) <= b.tolerance else "deviation"
        rows.append(
            {
                **asdict(b),
                "our_value": None if value is None else round(value, 3),
                "difference": diff,
                "status": status,
            }
        )
    payload = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "results": rows}
    path = paths.reports_dir() / "replication.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return rows
