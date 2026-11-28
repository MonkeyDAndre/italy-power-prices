# Plan 2 — Metrics, extensions and replication of Ember figures

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Compute every metric of the spec (M1–M7 and the §6.1 extensions) from the processed tables, write small metric tables for the dashboard, and produce a replication report comparing our values with figures published by Ember.

**Architecture:** One module per metric family under `src/italy_power/metrics/`, each made of pure, tested functions on DataFrames. `metrics/build.py` reads the processed and interim tables, runs the functions and writes metric tables to `data/processed/metrics/` (one Parquet file each). `replication.py` computes each Ember benchmark from those tables and writes `reports/replication.json`. Two new CLI commands: `metrics` and `replicate`; `all` runs them after `build`.

**Tech Stack:** as Plan 1 (pandas 2.3, pyarrow, Typer, pytest, ruff, mypy).

**Spec:** `docs/design/2026-11-27-design.md` (§2, §5, §6, §6.1)

This is plan 2 of 3. It builds on Plan 1 (data pipeline). Plan 3 builds the dashboard on the metric tables produced here.

## Global Constraints

- All Plan 1 global constraints still apply (UTC storage, `Europe/Rome` local hours, zones and neighbours, no GME, no "PUN"/"IG Index", restricted sources only in `data/interim/`, tests never call the network, Conventional Commits).
- Locally every tool runs as `uv run python -m <tool>`; the CLI runs as `uv run python -m italy_power <command>`.
- Gas power cost (spec M2): `gas_price / efficiency + carbon_intensity × carbon_price + 2` €/MWh with efficiency `0.5`, carbon intensity `0.37` tCO₂/MWh at 50 % efficiency (scaled as `0.185 / efficiency` for other efficiencies), variable O&M `2.0` €/MWh.
- Gas influence (spec M3): share of intervals with `price ≥ gas power cost`; default on **hourly** prices; 15-minute view from 2025-10-01. The Ember condition "only when gas cost exceeds coal cost" is NOT applied (no free coal price) — documented limitation.
- Fixed windows (spec M4), local hour-beginning: gas-peak hours `0–5` and `17–22`; solar hours `7–15`. Mix classification thresholds: gas share `> 0.20`, solar share `> 0.20`.
- Evening peak (spec M5): local hour `19` (19:00–20:00). Shares are **of demand (load)** and aggregated as ratio of sums.
- Daily spread (spec M6): per day, mean of the 7 highest minus mean of the 7 lowest **hourly** prices; days with fewer than 20 hourly prices are skipped.
- Battery arbitrage extension: one cycle per day, round-trip efficiency `0.85`, durations `2` and `4` hours, perfect foresight upper bound: value per MW per day = `0.85 × sum(top d prices) − sum(bottom d prices)`.
- National price: label `IT` = load-weighted average of the seven zonal prices, computed only for intervals where all seven zones have both price and load. Averages over time are load-weighted where load exists (Ember's method), simple means otherwise.
- Published metric tables may contain the derived gas power cost (`srmc_eur_mwh`) but never raw EEX values (gas or carbon prices).

## Generation categories (used by `metrics/common.py`)

- Renewable: `Biomass`, `Geothermal`, `Hydro Run-of-river and pondage`, `Hydro Water Reservoir`, `Solar`, `Wind Offshore`, `Wind Onshore`, `Other renewable`, `Marine`.
- Fossil: `Fossil Gas`, `Fossil Hard coal`, `Fossil Oil`, `Fossil Coal-derived gas`, `Fossil Brown coal/Lignite`, `Fossil Oil shale`, `Fossil Peat`.
- Storage (excluded from total generation): `Hydro Pumped Storage`, `Energy storage`. Batteries = `Energy storage` (generation = discharge, consumption = charge).
- Everything else (`Nuclear`, `Waste`, `Other`) counts in total generation but in no group.

## File structure (created by this plan)

```
src/italy_power/metrics/
  __init__.py
  common.py         hourly aggregation, local time columns, generation categories, seasons
  prices.py         national load-weighted price, hourly price table, averages, price features
  mix.py            hourly generation mix and shares per area
  gas_cost.py       gas power cost (SRMC), efficiency sensitivity
  gas_influence.py  interval flags, shares, heatmap, gap quantiles, renewable bins, sensitivity
  hours.py          fixed windows and mix-based classification, window averages
  evening_peak.py   evening peak shares, daily profiles, evening ramp
  spread.py         daily spread, battery arbitrage value
  build.py          builds data/processed/metrics/*.parquet
src/italy_power/replication.py
tests/metrics/__init__.py, test_common.py, test_prices.py, test_mix.py, test_gas_cost.py,
  test_gas_influence.py, test_hours.py, test_evening_peak.py, test_spread.py, test_build.py
tests/test_replication.py
docs/methodology.md
```

---

### Task 1: Metric helpers

**Files:**
- Create: `src/italy_power/metrics/__init__.py` (docstring only), `src/italy_power/metrics/common.py`, `tests/metrics/__init__.py` (empty), `tests/metrics/test_common.py`

**Interfaces:**
- Produces:
  - constants `RENEWABLE`, `FOSSIL`, `STORAGE`, `WIND` (frozensets of `psr_type` names as in "Generation categories"), `SOLAR = "Solar"`, `GAS = "Fossil Gas"`, `BATTERY = "Energy storage"`
  - `to_hourly(df: pd.DataFrame, value_col: str, keys: list[str]) -> pd.DataFrame` — floors UTC `timestamp` to the hour and averages `value_col` per `keys + timestamp`; returns columns `[*keys, "timestamp", value_col]`
  - `add_local_time(df: pd.DataFrame) -> pd.DataFrame` — adds `local_date` (naive Timestamp at midnight), `local_hour` (int), `month` (naive Timestamp, first of month), `weekend` (bool), `season` (`"winter"|"spring"|"summer"|"autumn"`) from the UTC `timestamp`, in `Europe/Rome`
  - `SEASONS: dict[int, str]` month → season (Dec–Feb winter, Mar–May spring, Jun–Aug summer, Sep–Nov autumn)

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_common.py`

```python
import pandas as pd

from italy_power.metrics import common


def test_to_hourly_averages_quarter_hours() -> None:
    ts = pd.date_range("2025-10-01 00:00", periods=8, freq="15min", tz="UTC")
    df = pd.DataFrame({"area": "IT_NORD", "timestamp": ts, "price": [1, 2, 3, 4, 10, 10, 10, 10.0]})
    out = common.to_hourly(df, "price", ["area"])
    assert list(out.columns) == ["area", "timestamp", "price"]
    assert out["price"].tolist() == [2.5, 10.0]
    assert out["timestamp"].tolist() == list(pd.date_range("2025-10-01", periods=2, freq="1h", tz="UTC"))


def test_add_local_time_uses_rome_time() -> None:
    df = pd.DataFrame({"timestamp": pd.to_datetime(["2025-07-01 22:00", "2025-01-04 12:00"], utc=True)})
    out = common.add_local_time(df)
    assert out["local_date"].tolist() == [pd.Timestamp("2025-07-02"), pd.Timestamp("2025-01-04")]
    assert out["local_hour"].tolist() == [0, 13]
    assert out["month"].tolist() == [pd.Timestamp("2025-07-01"), pd.Timestamp("2025-01-01")]
    assert out["weekend"].tolist() == [False, True]
    assert out["season"].tolist() == ["summer", "winter"]


def test_categories_are_disjoint() -> None:
    assert not (common.RENEWABLE & common.FOSSIL)
    assert not (common.RENEWABLE & common.STORAGE)
    assert not (common.FOSSIL & common.STORAGE)
    assert common.WIND <= common.RENEWABLE
    assert common.SOLAR in common.RENEWABLE
    assert common.GAS in common.FOSSIL
    assert common.BATTERY in common.STORAGE
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run python -m pytest tests/metrics/test_common.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'italy_power.metrics'`.

- [ ] **Step 3: Implement** — `src/italy_power/metrics/common.py`

```python
"""Shared helpers for metrics: hourly aggregation, local time columns, generation groups."""

from __future__ import annotations

import pandas as pd

from italy_power import config

RENEWABLE = frozenset({
    "Biomass", "Geothermal", "Hydro Run-of-river and pondage", "Hydro Water Reservoir",
    "Solar", "Wind Offshore", "Wind Onshore", "Other renewable", "Marine",
})
FOSSIL = frozenset({
    "Fossil Gas", "Fossil Hard coal", "Fossil Oil", "Fossil Coal-derived gas",
    "Fossil Brown coal/Lignite", "Fossil Oil shale", "Fossil Peat",
})
STORAGE = frozenset({"Hydro Pumped Storage", "Energy storage"})
WIND = frozenset({"Wind Offshore", "Wind Onshore"})
SOLAR = "Solar"
GAS = "Fossil Gas"
BATTERY = "Energy storage"

SEASONS: dict[int, str] = {
    12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
    6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn",
}


def to_hourly(df: pd.DataFrame, value_col: str, keys: list[str]) -> pd.DataFrame:
    """Average values within each UTC hour (Italian offsets are whole hours)."""
    hourly = df.assign(timestamp=df["timestamp"].dt.floor("h"))
    return hourly.groupby([*keys, "timestamp"], as_index=False)[value_col].mean()


def add_local_time(df: pd.DataFrame) -> pd.DataFrame:
    local = df["timestamp"].dt.tz_convert(config.LOCAL_TZ)
    local_date = local.dt.tz_localize(None).dt.normalize()
    return df.assign(
        local_date=local_date,
        local_hour=local.dt.hour,
        month=local_date.dt.to_period("M").dt.to_timestamp(),
        weekend=local.dt.dayofweek >= 5,
        season=local.dt.month.map(SEASONS),
    )
```

- [ ] **Step 4: Run the tests** — `uv run python -m pytest tests/metrics/test_common.py -q` → `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/metrics/__init__.py src/italy_power/metrics/common.py tests/metrics/__init__.py tests/metrics/test_common.py
git commit -m "feat: add metric helpers for hourly and local time"
```

---

### Task 2: Prices — national price, hourly table, averages, features (M1, M7)

**Files:**
- Create: `src/italy_power/metrics/prices.py`, `tests/metrics/test_prices.py`

**Interfaces:**
- Consumes: processed tables `prices` (`area, timestamp, resolution_minutes, price_eur_mwh`) and `load` (`area, timestamp, resolution_minutes, load_mw`); `common.to_hourly`, `common.add_local_time`; `config.ITALIAN_ZONES`, `config.ITALY`
- Produces:
  - `national_price(prices, load, resolution: int = 60) -> DataFrame[area="IT", timestamp, price_eur_mwh, load_mw]` (`resolution` 60 → hourly from all data; 15 → only rows with `resolution_minutes == 15`)
  - `hourly_prices(prices, load) -> DataFrame[area, timestamp, price_eur_mwh, load_mw]` — hourly price for every area in `prices` plus `IT`; `load_mw` = hourly load where the area has load data (zones, IT, ES), else NaN
  - `quarter_hour_prices(prices, load) -> DataFrame[area, timestamp, price_eur_mwh, load_mw]` — 15-minute rows only (Italian zones + `IT`)
  - `average_price(df, by: list[str]) -> DataFrame[*by, price_eur_mwh]` — load-weighted where `load_mw` is present for the group, simple mean otherwise
  - `price_features(df, by: list[str]) -> DataFrame[*by, intervals, zero_or_negative, negative, midday_price]` — `df` must carry `local_hour` (from `add_local_time`); midday = simple mean of local hours 11–13

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_prices.py`

```python
import numpy as np
import pandas as pd
import pytest

from italy_power import config
from italy_power.metrics import common, prices


def _frame(areas, values, column, ts="2025-06-01 10:00", res=60, periods=1, freq="1h"):
    stamps = pd.date_range(ts, periods=periods, freq=freq, tz="UTC")
    rows = [
        {"area": a, "timestamp": t, "resolution_minutes": res, column: v}
        for a, v in zip(areas, values, strict=True) for t in stamps
    ]
    return pd.DataFrame(rows)


ZONES = list(config.ITALIAN_ZONES)
PRICES = [10.0 * (i + 1) for i in range(7)]
LOADS = [100.0 * (i + 1) for i in range(7)]


def test_national_price_is_load_weighted() -> None:
    p = _frame(ZONES, PRICES, "price_eur_mwh")
    load = _frame(ZONES, LOADS, "load_mw")
    out = prices.national_price(p, load)
    expected = np.dot(PRICES, LOADS) / sum(LOADS)
    assert out["area"].tolist() == ["IT"]
    assert out["price_eur_mwh"].iloc[0] == pytest.approx(expected)
    assert out["load_mw"].iloc[0] == pytest.approx(sum(LOADS))


def test_national_price_drops_incomplete_intervals() -> None:
    p = _frame(ZONES[:-1], PRICES[:-1], "price_eur_mwh")
    load = _frame(ZONES, LOADS, "load_mw")
    assert prices.national_price(p, load).empty


def test_national_price_quarter_hour_uses_only_15_minute_rows() -> None:
    p = pd.concat([
        _frame(ZONES, PRICES, "price_eur_mwh", ts="2025-09-30 10:00", res=60),
        _frame(ZONES, PRICES, "price_eur_mwh", ts="2025-10-01 10:00", res=15, periods=4, freq="15min"),
    ])
    load = _frame(ZONES, LOADS, "load_mw", ts="2025-09-30 10:00", res=15, periods=200, freq="15min")
    out = prices.national_price(p, load, resolution=15)
    assert len(out) == 4
    assert out["timestamp"].min() == pd.Timestamp("2025-10-01 10:00", tz="UTC")


def test_hourly_prices_adds_italy_and_keeps_neighbours() -> None:
    p = pd.concat([_frame(ZONES, PRICES, "price_eur_mwh"), _frame(["ES", "FR"], [40.0, 60.0], "price_eur_mwh")])
    load = pd.concat([_frame(ZONES, LOADS, "load_mw"), _frame(["ES"], [500.0], "load_mw")])
    out = prices.hourly_prices(p, load)
    assert set(out["area"]) == {*ZONES, "IT", "ES", "FR"}
    by_area = out.set_index("area")
    assert by_area.loc["ES", "load_mw"] == 500.0
    assert np.isnan(by_area.loc["FR", "load_mw"])


def test_average_price_weighted_and_fallback() -> None:
    df = pd.DataFrame({
        "area": ["A", "A", "B", "B"],
        "price_eur_mwh": [10.0, 20.0, 10.0, 20.0],
        "load_mw": [100.0, 300.0, np.nan, np.nan],
    })
    out = prices.average_price(df, ["area"]).set_index("area")["price_eur_mwh"]
    assert out["A"] == pytest.approx(17.5)
    assert out["B"] == pytest.approx(15.0)


def test_price_features() -> None:
    ts = pd.date_range("2025-06-01 00:00", periods=24, freq="1h", tz="Europe/Rome").tz_convert("UTC")
    values = [50.0] * 24
    values[11], values[12], values[13] = -5.0, 0.0, 5.0
    df = common.add_local_time(pd.DataFrame({"area": "IT", "timestamp": ts, "price_eur_mwh": values}))
    out = prices.price_features(df, ["area"]).iloc[0]
    assert out["intervals"] == 24
    assert out["zero_or_negative"] == 2
    assert out["negative"] == 1
    assert out["midday_price"] == pytest.approx(0.0)
```

- [ ] **Step 2: Run to verify failure** — `uv run python -m pytest tests/metrics/test_prices.py -q` → FAIL (ImportError).

- [ ] **Step 3: Implement** — `src/italy_power/metrics/prices.py`

```python
"""Prices: Italian national load-weighted price, hourly/15-min tables, averages, features."""

from __future__ import annotations

import pandas as pd

from italy_power import config
from italy_power.metrics.common import to_hourly

MIDDAY_HOURS = (11, 12, 13)
_COLUMNS = ["area", "timestamp", "price_eur_mwh", "load_mw"]


def _zonal(prices: pd.DataFrame, load: pd.DataFrame, resolution: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    zones = list(config.ITALIAN_ZONES)
    p = prices[prices["area"].isin(zones)]
    ld = load[load["area"].isin(zones)]
    if resolution == 60:
        return to_hourly(p, "price_eur_mwh", ["area"]), to_hourly(ld, "load_mw", ["area"])
    p = p[p["resolution_minutes"] == resolution][["area", "timestamp", "price_eur_mwh"]]
    ld = ld[ld["resolution_minutes"] == resolution][["area", "timestamp", "load_mw"]]
    return p, ld


def national_price(prices: pd.DataFrame, load: pd.DataFrame, resolution: int = 60) -> pd.DataFrame:
    """Load-weighted average of the seven zonal prices; only intervals where all zones report."""
    p, ld = _zonal(prices, load, resolution)
    merged = p.merge(ld, on=["area", "timestamp"], how="inner")
    merged["weighted"] = merged["price_eur_mwh"] * merged["load_mw"]
    agg = merged.groupby("timestamp", as_index=False).agg(
        weighted=("weighted", "sum"), load_mw=("load_mw", "sum"), zones=("area", "nunique"))
    agg = agg[agg["zones"] == len(config.ITALIAN_ZONES)]
    agg["price_eur_mwh"] = agg["weighted"] / agg["load_mw"]
    return agg.assign(area=config.ITALY)[_COLUMNS].reset_index(drop=True)


def hourly_prices(prices: pd.DataFrame, load: pd.DataFrame) -> pd.DataFrame:
    p = to_hourly(prices, "price_eur_mwh", ["area"])
    ld = to_hourly(load, "load_mw", ["area"])
    areas = p.merge(ld, on=["area", "timestamp"], how="left")
    national = national_price(prices, load, resolution=60)
    return pd.concat([areas[_COLUMNS], national], ignore_index=True)


def quarter_hour_prices(prices: pd.DataFrame, load: pd.DataFrame) -> pd.DataFrame:
    p, ld = _zonal(prices, load, 15)
    zones = p.merge(ld, on=["area", "timestamp"], how="left")
    national = national_price(prices, load, resolution=15)
    return pd.concat([zones[_COLUMNS], national], ignore_index=True)


def average_price(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Load-weighted mean price per group where load exists (Ember's method), else simple mean."""
    has_load = df["load_mw"].notna()
    work = df.assign(
        weighted=(df["price_eur_mwh"] * df["load_mw"]).where(has_load),
        weight=df["load_mw"].where(has_load),
    )
    agg = work.groupby(by, as_index=False).agg(
        weighted=("weighted", "sum"), weight=("weight", "sum"), simple=("price_eur_mwh", "mean"))
    weighted_mean = agg["weighted"] / agg["weight"].where(agg["weight"] > 0)
    agg["price_eur_mwh"] = weighted_mean.fillna(agg["simple"])
    return agg[[*by, "price_eur_mwh"]]


def price_features(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    work = df.assign(
        zero_or_negative=df["price_eur_mwh"] <= 0,
        negative=df["price_eur_mwh"] < 0,
        midday=df["price_eur_mwh"].where(df["local_hour"].isin(MIDDAY_HOURS)),
    )
    return work.groupby(by, as_index=False).agg(
        intervals=("price_eur_mwh", "size"),
        zero_or_negative=("zero_or_negative", "sum"),
        negative=("negative", "sum"),
        midday_price=("midday", "mean"),
    )
```

- [ ] **Step 4: Run the tests** — `uv run python -m pytest tests/metrics/test_prices.py -q` → `6 passed`.

- [ ] **Step 5: Commit** — `git add src/italy_power/metrics/prices.py tests/metrics/test_prices.py` then `git commit -m "feat: add national price, hourly prices and price features"`

---

### Task 3: Generation mix

**Files:**
- Create: `src/italy_power/metrics/mix.py`, `tests/metrics/test_mix.py`

**Interfaces:**
- Consumes: processed `generation` (`area, timestamp, resolution_minutes, psr_type, direction, mw`), processed `load`; `common.*`
- Produces: `generation_mix(generation, load) -> DataFrame` hourly per area with columns
  `area, timestamp, load_mw, total_generation_mw, solar_mw, wind_mw, renewable_mw, gas_mw, fossil_mw, battery_mw, battery_charge_mw, solar_share, wind_solar_share, renewable_share, gas_share, fossil_share`
  (`total_generation_mw` = generation-direction sum over all types except `STORAGE`; shares = group / total; `battery_mw` = `Energy storage` generation; `battery_charge_mw` = `Energy storage` consumption; missing types count as 0)

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_mix.py`

```python
import pandas as pd
import pytest

from italy_power.metrics import mix

TS = pd.Timestamp("2025-06-01 10:00", tz="UTC")


def _gen(rows):
    return pd.DataFrame([
        {"area": "IT", "timestamp": TS, "resolution_minutes": 60, "psr_type": t, "direction": d, "mw": v}
        for t, d, v in rows
    ])


def test_generation_mix_shares_exclude_storage() -> None:
    gen = _gen([
        ("Solar", "generation", 300.0),
        ("Wind Onshore", "generation", 100.0),
        ("Fossil Gas", "generation", 400.0),
        ("Hydro Pumped Storage", "generation", 50.0),
        ("Energy storage", "generation", 20.0),
        ("Energy storage", "consumption", 30.0),
    ])
    load = pd.DataFrame({"area": ["IT"], "timestamp": [TS], "resolution_minutes": [60], "load_mw": [1000.0]})
    row = mix.generation_mix(gen, load).iloc[0]
    assert row["total_generation_mw"] == pytest.approx(800.0)
    assert row["solar_share"] == pytest.approx(0.375)
    assert row["wind_solar_share"] == pytest.approx(0.5)
    assert row["renewable_share"] == pytest.approx(0.5)
    assert row["gas_share"] == pytest.approx(0.5)
    assert row["fossil_share"] == pytest.approx(0.5)
    assert row["battery_mw"] == pytest.approx(20.0)
    assert row["battery_charge_mw"] == pytest.approx(30.0)
    assert row["load_mw"] == pytest.approx(1000.0)


def test_generation_mix_missing_types_are_zero() -> None:
    gen = _gen([("Fossil Gas", "generation", 400.0)])
    load = pd.DataFrame({"area": ["IT"], "timestamp": [TS], "resolution_minutes": [60], "load_mw": [400.0]})
    row = mix.generation_mix(gen, load).iloc[0]
    assert row["solar_mw"] == 0.0
    assert row["battery_mw"] == 0.0
    assert row["gas_share"] == pytest.approx(1.0)
```

- [ ] **Step 2: Run to verify failure** — `uv run python -m pytest tests/metrics/test_mix.py -q` → FAIL.

- [ ] **Step 3: Implement** — `src/italy_power/metrics/mix.py`

```python
"""Hourly generation mix and shares per area."""

from __future__ import annotations

import pandas as pd

from italy_power.metrics.common import BATTERY, FOSSIL, GAS, RENEWABLE, SOLAR, STORAGE, WIND, to_hourly


def _sum(wide: pd.DataFrame, types: frozenset[str] | set[str]) -> pd.Series:
    cols = [c for c in wide.columns if c in types]
    return wide[cols].sum(axis=1) if cols else pd.Series(0.0, index=wide.index)


def generation_mix(generation: pd.DataFrame, load: pd.DataFrame) -> pd.DataFrame:
    hourly = to_hourly(generation, "mw", ["area", "psr_type", "direction"])
    gen = hourly[hourly["direction"] == "generation"]
    wide = gen.pivot_table(index=["area", "timestamp"], columns="psr_type", values="mw",
                           aggfunc="sum", fill_value=0.0)
    charge = hourly[(hourly["direction"] == "consumption") & (hourly["psr_type"] == BATTERY)]
    out = pd.DataFrame(index=wide.index)
    producing = [c for c in wide.columns if c not in STORAGE]
    out["total_generation_mw"] = wide[producing].sum(axis=1)
    out["solar_mw"] = _sum(wide, {SOLAR})
    out["wind_mw"] = _sum(wide, WIND)
    out["renewable_mw"] = _sum(wide, RENEWABLE)
    out["gas_mw"] = _sum(wide, {GAS})
    out["fossil_mw"] = _sum(wide, FOSSIL)
    out["battery_mw"] = _sum(wide, {BATTERY})
    out = out.reset_index()
    out = out.merge(charge[["area", "timestamp", "mw"]].rename(columns={"mw": "battery_charge_mw"}),
                    on=["area", "timestamp"], how="left")
    out["battery_charge_mw"] = out["battery_charge_mw"].fillna(0.0)
    total = out["total_generation_mw"].where(out["total_generation_mw"] > 0)
    out["solar_share"] = out["solar_mw"] / total
    out["wind_solar_share"] = (out["solar_mw"] + out["wind_mw"]) / total
    out["renewable_share"] = out["renewable_mw"] / total
    out["gas_share"] = out["gas_mw"] / total
    out["fossil_share"] = out["fossil_mw"] / total
    ld = to_hourly(load, "load_mw", ["area"])
    out = out.merge(ld, on=["area", "timestamp"], how="left")
    cols = ["area", "timestamp", "load_mw", "total_generation_mw", "solar_mw", "wind_mw",
            "renewable_mw", "gas_mw", "fossil_mw", "battery_mw", "battery_charge_mw",
            "solar_share", "wind_solar_share", "renewable_share", "gas_share", "fossil_share"]
    return out[cols]
```

- [ ] **Step 4: Run the tests** → `2 passed`.
- [ ] **Step 5: Commit** — `git commit -m "feat: add hourly generation mix and shares"` (stage the two files).

---

### Task 4: Gas power cost (M2)

**Files:**
- Create: `src/italy_power/metrics/gas_cost.py`, `tests/metrics/test_gas_cost.py`

**Interfaces:**
- Consumes: interim `gas_daily` (`date, ttf_eur_mwh, gas_source`), interim `carbon_daily` (`date, eua_eur_t, carbon_source`)
- Produces:
  - constants `EFFICIENCY = 0.5`, `CARBON_INTENSITY_AT_50 = 0.37`, `VARIABLE_OM = 2.0`
  - `carbon_intensity(efficiency: float) -> float` = `0.37 * 0.5 / efficiency`
  - `gas_power_cost(gas, carbon, efficiency: float = EFFICIENCY) -> DataFrame[date, srmc_eur_mwh, gas_source]` (inner join on date; rows with NaN dropped). Output contains no raw gas or carbon columns.

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_gas_cost.py`

```python
import pandas as pd
import pytest

from italy_power.metrics import gas_cost

GAS = pd.DataFrame({"date": pd.to_datetime(["2026-03-02", "2026-03-03"]),
                    "ttf_eur_mwh": [40.0, float("nan")], "gas_source": ["eex_ngp", "missing"]})
CARBON = pd.DataFrame({"date": pd.to_datetime(["2026-03-02", "2026-03-03"]),
                       "eua_eur_t": [80.0, 80.0], "carbon_source": ["eex_auction"] * 2})


def test_gas_power_cost_ember_formula() -> None:
    out = gas_cost.gas_power_cost(GAS, CARBON)
    assert list(out.columns) == ["date", "srmc_eur_mwh", "gas_source"]
    assert len(out) == 1  # the day without a gas price is dropped
    assert out["srmc_eur_mwh"].iloc[0] == pytest.approx(40 / 0.5 + 0.37 * 80 + 2)


def test_efficiency_scales_fuel_and_carbon() -> None:
    out = gas_cost.gas_power_cost(GAS, CARBON, efficiency=0.45)
    assert out["srmc_eur_mwh"].iloc[0] == pytest.approx(40 / 0.45 + (0.185 / 0.45) * 80 + 2)
    assert gas_cost.carbon_intensity(0.5) == pytest.approx(0.37)
```

- [ ] **Step 2: Run to verify failure** → FAIL.

- [ ] **Step 3: Implement** — `src/italy_power/metrics/gas_cost.py`

```python
"""Short-run marginal cost of gas power (Ember method): fuel + carbon + variable O&M."""

from __future__ import annotations

import pandas as pd

EFFICIENCY = 0.5  # HHV basis
CARBON_INTENSITY_AT_50 = 0.37  # tCO2 per MWh of electricity at 50 % efficiency
VARIABLE_OM = 2.0  # EUR/MWh


def carbon_intensity(efficiency: float) -> float:
    return CARBON_INTENSITY_AT_50 * EFFICIENCY / efficiency


def gas_power_cost(gas: pd.DataFrame, carbon: pd.DataFrame, efficiency: float = EFFICIENCY) -> pd.DataFrame:
    merged = gas.merge(carbon[["date", "eua_eur_t"]], on="date", how="inner")
    merged["srmc_eur_mwh"] = (
        merged["ttf_eur_mwh"] / efficiency
        + carbon_intensity(efficiency) * merged["eua_eur_t"]
        + VARIABLE_OM
    )
    out = merged.dropna(subset=["srmc_eur_mwh"])
    return out[["date", "srmc_eur_mwh", "gas_source"]].reset_index(drop=True)
```

- [ ] **Step 4: Run the tests** → `2 passed`.
- [ ] **Step 5: Commit** — `git commit -m "feat: add gas power cost (SRMC)"`.

---

### Task 5: Gas influence and its extensions (M3, §6.1 B)

**Files:**
- Create: `src/italy_power/metrics/gas_influence.py`, `tests/metrics/test_gas_influence.py`

**Interfaces:**
- Consumes: hourly or 15-minute price table (`area, timestamp, price_eur_mwh, …`), cost table from Task 4, mix table from Task 3, `common.add_local_time`, `gas_cost.gas_power_cost`
- Produces:
  - `flag_intervals(prices, cost) -> DataFrame` = prices + local time columns + `srmc_eur_mwh`, `gas_source`, `gap_eur_mwh` (= price − srmc), `influenced` (bool, price ≥ srmc); cost joined on local delivery date (`local_date == date`)
  - `share(flags, by: list[str]) -> DataFrame[*by, intervals, influenced_share]`
  - `heatmap(flags, area: str) -> DataFrame` index = `month`, columns = `local_hour` 0–23, values = influenced share
  - `gap_quantiles(flags, by, quantiles=(0.1, 0.25, 0.5, 0.75, 0.9)) -> DataFrame[*by, q10, q25, q50, q75, q90]`
  - `share_by_wind_solar(flags, mix, bins: int = 10) -> DataFrame[area, wind_solar_bin, intervals, influenced_share]` (`wind_solar_bin` = lower edge, 0.0, 0.1, …)
  - `sensitivity(prices, gas, carbon, wb_monthly_gas, by, efficiencies=(0.45, 0.5, 0.55)) -> DataFrame[scenario, *by, intervals, influenced_share]` with scenarios `"efficiency_45"`, `"efficiency_50"`, `"efficiency_55"` (blended daily gas) and `"monthly_gas_only"` (World Bank monthly price for every day, efficiency 0.5). `wb_monthly_gas` columns: `month, eur_mwh`.

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_gas_influence.py`

```python
import pandas as pd
import pytest

from italy_power.metrics import gas_influence

DAY = pd.Timestamp("2026-03-02")


def _prices(values, area="IT", start="2026-03-02 00:00"):
    ts = pd.date_range(start, periods=len(values), freq="1h", tz="Europe/Rome").tz_convert("UTC")
    return pd.DataFrame({"area": area, "timestamp": ts, "price_eur_mwh": values})


COST = pd.DataFrame({"date": [DAY], "srmc_eur_mwh": [100.0], "gas_source": ["eex_ngp"]})


def test_flag_intervals() -> None:
    out = gas_influence.flag_intervals(_prices([120.0, 90.0, 100.0]), COST)
    assert out["influenced"].tolist() == [True, False, True]
    assert out["gap_eur_mwh"].tolist() == [20.0, -10.0, 0.0]
    assert set(out["gas_source"]) == {"eex_ngp"}


def test_share_and_heatmap() -> None:
    flags = gas_influence.flag_intervals(_prices([120.0, 90.0, 110.0, 80.0]), COST)
    assert gas_influence.share(flags, ["area"])["influenced_share"].iloc[0] == pytest.approx(0.5)
    hm = gas_influence.heatmap(flags, "IT")
    assert hm.loc[pd.Timestamp("2026-03-01"), 0] == 1.0
    assert hm.loc[pd.Timestamp("2026-03-01"), 1] == 0.0


def test_gap_quantiles() -> None:
    flags = gas_influence.flag_intervals(_prices([100.0 + d for d in range(-50, 51, 10)]), COST)
    q = gas_influence.gap_quantiles(flags, ["area"]).iloc[0]
    assert q["q50"] == pytest.approx(0.0)


def test_share_by_wind_solar() -> None:
    flags = gas_influence.flag_intervals(_prices([120.0, 90.0]), COST)
    mix = flags[["area", "timestamp"]].assign(wind_solar_share=[0.05, 0.65])
    out = gas_influence.share_by_wind_solar(flags, mix)
    assert out["wind_solar_bin"].tolist() == [0.0, 0.6]
    assert out["influenced_share"].tolist() == [1.0, 0.0]


def test_sensitivity_scenarios() -> None:
    prices = _prices([85.0])
    gas = pd.DataFrame({"date": [DAY], "ttf_eur_mwh": [40.0], "gas_source": ["eex_ngp"]})
    carbon = pd.DataFrame({"date": [DAY], "eua_eur_t": [0.0], "carbon_source": ["eex_auction"]})
    monthly = pd.DataFrame({"month": [pd.Timestamp("2026-03-01")], "eur_mwh": [50.0]})
    out = gas_influence.sensitivity(prices, gas, carbon, monthly, ["area"]).set_index("scenario")
    # costs: eff 0.45 -> 90.9, 0.5 -> 82, 0.55 -> 74.7 ; monthly-only (50 EUR) -> 102
    assert out.loc["efficiency_45", "influenced_share"] == 0.0
    assert out.loc["efficiency_50", "influenced_share"] == 1.0
    assert out.loc["efficiency_55", "influenced_share"] == 1.0
    assert out.loc["monthly_gas_only", "influenced_share"] == 0.0
```

- [ ] **Step 2: Run to verify failure** → FAIL.

- [ ] **Step 3: Implement** — `src/italy_power/metrics/gas_influence.py`

```python
"""Gas influence: share of intervals with price at or above the gas power cost, and extensions."""

from __future__ import annotations

import pandas as pd

from italy_power.metrics.common import add_local_time
from italy_power.metrics.gas_cost import EFFICIENCY, gas_power_cost

QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)


def flag_intervals(prices: pd.DataFrame, cost: pd.DataFrame) -> pd.DataFrame:
    df = add_local_time(prices)
    df = df.merge(cost.rename(columns={"date": "local_date"}), on="local_date", how="inner")
    df["gap_eur_mwh"] = df["price_eur_mwh"] - df["srmc_eur_mwh"]
    df["influenced"] = df["price_eur_mwh"] >= df["srmc_eur_mwh"]
    return df


def share(flags: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    return flags.groupby(by, as_index=False).agg(
        intervals=("influenced", "size"), influenced_share=("influenced", "mean"))


def heatmap(flags: pd.DataFrame, area: str) -> pd.DataFrame:
    sub = flags[flags["area"] == area]
    return sub.pivot_table(index="month", columns="local_hour", values="influenced", aggfunc="mean")


def gap_quantiles(flags: pd.DataFrame, by: list[str], quantiles: tuple[float, ...] = QUANTILES) -> pd.DataFrame:
    q = flags.groupby(by)["gap_eur_mwh"].quantile(list(quantiles)).unstack()
    q.columns = [f"q{round(c * 100)}" for c in q.columns]
    return q.reset_index()


def share_by_wind_solar(flags: pd.DataFrame, mix: pd.DataFrame, bins: int = 10) -> pd.DataFrame:
    df = flags.merge(mix[["area", "timestamp", "wind_solar_share"]], on=["area", "timestamp"], how="inner")
    df = df.dropna(subset=["wind_solar_share"])
    df["wind_solar_bin"] = (df["wind_solar_share"].clip(0, 0.9999) * bins).astype(int) / bins
    return share(df, ["area", "wind_solar_bin"])


def sensitivity(
    prices: pd.DataFrame, gas: pd.DataFrame, carbon: pd.DataFrame, wb_monthly_gas: pd.DataFrame,
    by: list[str], efficiencies: tuple[float, ...] = (0.45, 0.5, 0.55),
) -> pd.DataFrame:
    frames = []
    for eff in efficiencies:
        flags = flag_intervals(prices, gas_power_cost(gas, carbon, efficiency=eff))
        frames.append(share(flags, by).assign(scenario=f"efficiency_{round(eff * 100)}"))
    monthly = gas[["date"]].assign(month=gas["date"].dt.to_period("M").dt.to_timestamp())
    monthly = monthly.merge(wb_monthly_gas, on="month", how="inner")
    monthly_gas = pd.DataFrame({"date": monthly["date"], "ttf_eur_mwh": monthly["eur_mwh"],
                                "gas_source": "worldbank_monthly"})
    flags = flag_intervals(prices, gas_power_cost(monthly_gas, carbon, efficiency=EFFICIENCY))
    frames.append(share(flags, by).assign(scenario="monthly_gas_only"))
    out = pd.concat(frames, ignore_index=True)
    return out[["scenario", *by, "intervals", "influenced_share"]]
```

- [ ] **Step 4: Run the tests** → `5 passed`.
- [ ] **Step 5: Commit** — `git commit -m "feat: add gas influence metric and extensions"`.

---

### Task 6: Gas hours vs solar hours (M4, §6.1 A1)

**Files:**
- Create: `src/italy_power/metrics/hours.py`, `tests/metrics/test_hours.py`

**Interfaces:**
- Consumes: hourly price table with local time columns (`add_local_time`), mix table
- Produces:
  - `GAS_PEAK_HOURS = frozenset(range(0, 6)) | frozenset(range(17, 23))`, `SOLAR_HOURS = frozenset(range(7, 16))`, `MIX_THRESHOLD = 0.20`
  - `classify_fixed(df) -> df + "window"` (`"gas_peak" | "solar" | "other"`, from `local_hour`)
  - `classify_by_mix(df, mix) -> df + "gas_dependent"`, `"solar_rich"` (bools; join on `area, timestamp`; gas_share > 0.20, solar_share > 0.20)
  - `window_prices(df, by) -> DataFrame[*by, window, intervals, price_eur_mwh, zero_or_negative]` (simple mean price, Ember)
  - `mix_class_prices(df, by) -> DataFrame[*by, mix_class, intervals, price_eur_mwh]` with `mix_class` in `"gas_dependent"`, `"solar_rich"` (an hour can count in both)

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_hours.py`

```python
import pandas as pd
import pytest

from italy_power.metrics import common, hours


def _day(values):
    ts = pd.date_range("2025-06-02 00:00", periods=24, freq="1h", tz="Europe/Rome").tz_convert("UTC")
    return common.add_local_time(pd.DataFrame({"area": "IT", "timestamp": ts, "price_eur_mwh": values}))


def test_classify_fixed_windows() -> None:
    df = hours.classify_fixed(_day([1.0] * 24)).set_index("local_hour")["window"]
    assert [df[h] for h in (0, 5, 6, 7, 15, 16, 17, 22, 23)] == [
        "gas_peak", "gas_peak", "other", "solar", "solar", "other", "gas_peak", "gas_peak", "other",
    ]


def test_window_prices_simple_mean() -> None:
    values = [100.0 if (h < 6 or 17 <= h < 23) else 20.0 for h in range(24)]
    values[12] = -1.0
    out = hours.window_prices(hours.classify_fixed(_day(values)), ["area"]).set_index("window")
    assert out.loc["gas_peak", "price_eur_mwh"] == pytest.approx(100.0)
    assert out.loc["gas_peak", "intervals"] == 12
    assert out.loc["solar", "zero_or_negative"] == 1


def test_classify_by_mix_and_mix_class_prices() -> None:
    df = _day([50.0] * 24)
    mix = df[["area", "timestamp"]].assign(gas_share=0.1, solar_share=0.1)
    mix.loc[0, "gas_share"] = 0.6
    mix.loc[12, "solar_share"] = 0.5
    out = hours.mix_class_prices(hours.classify_by_mix(df, mix), ["area"]).set_index("mix_class")
    assert out.loc["gas_dependent", "intervals"] == 1
    assert out.loc["solar_rich", "intervals"] == 1
```

- [ ] **Step 2: Run to verify failure** → FAIL.

- [ ] **Step 3: Implement** — `src/italy_power/metrics/hours.py`

```python
"""Prices in gas-dependent and solar hours: fixed windows (Ember) and mix-based classes."""

from __future__ import annotations

import numpy as np
import pandas as pd

GAS_PEAK_HOURS = frozenset(range(0, 6)) | frozenset(range(17, 23))
SOLAR_HOURS = frozenset(range(7, 16))
MIX_THRESHOLD = 0.20


def classify_fixed(df: pd.DataFrame) -> pd.DataFrame:
    hour = df["local_hour"]
    window = np.select(
        [hour.isin(GAS_PEAK_HOURS), hour.isin(SOLAR_HOURS)], ["gas_peak", "solar"], default="other")
    return df.assign(window=window)


def classify_by_mix(df: pd.DataFrame, mix: pd.DataFrame) -> pd.DataFrame:
    out = df.merge(mix[["area", "timestamp", "gas_share", "solar_share"]],
                   on=["area", "timestamp"], how="inner")
    return out.assign(gas_dependent=out["gas_share"] > MIX_THRESHOLD,
                      solar_rich=out["solar_share"] > MIX_THRESHOLD)


def window_prices(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    work = df.assign(zero_or_negative=df["price_eur_mwh"] <= 0)
    return work.groupby([*by, "window"], as_index=False).agg(
        intervals=("price_eur_mwh", "size"), price_eur_mwh=("price_eur_mwh", "mean"),
        zero_or_negative=("zero_or_negative", "sum"))


def mix_class_prices(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    frames = []
    for mix_class in ("gas_dependent", "solar_rich"):
        sub = df[df[mix_class]]
        agg = sub.groupby(by, as_index=False).agg(
            intervals=("price_eur_mwh", "size"), price_eur_mwh=("price_eur_mwh", "mean"))
        frames.append(agg.assign(mix_class=mix_class))
    return pd.concat(frames, ignore_index=True)[[*by, "mix_class", "intervals", "price_eur_mwh"]]
```

- [ ] **Step 4: Run the tests** → `3 passed`.
- [ ] **Step 5: Commit** — `git commit -m "feat: add gas-hour and solar-hour price metrics"`.

---

### Task 7: Evening peak, daily profiles and evening ramp (M5, §6.1 A2)

**Files:**
- Create: `src/italy_power/metrics/evening_peak.py`, `tests/metrics/test_evening_peak.py`

**Interfaces:**
- Consumes: mix table (Task 3), `common.add_local_time`
- Produces:
  - `EVENING_HOUR = 19`
  - `evening_peak_daily(mix) -> DataFrame[area, local_date, month, load_mw, fossil_mw, battery_mw]` (rows at local hour 19)
  - `evening_summary(daily, by) -> DataFrame[*by, days, fossil_share_of_demand, battery_share_of_demand, battery_gw]` (ratios of sums; `battery_gw` = mean `battery_mw` / 1000)
  - `daily_profile(mix, by) -> DataFrame[*by, local_hour, load_mw, solar_mw, wind_mw, gas_mw, fossil_mw, battery_mw, battery_charge_mw]` (means)
  - `evening_ramp(mix) -> DataFrame[area, local_date, trough_mw, peak_mw, ramp_mw_per_hour]` — net load = load − solar − wind; trough = min net load over local hours 10–16, peak = max over 16–22, ramp = (peak − trough) / max(1, peak hour − trough hour)

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_evening_peak.py`

```python
import pandas as pd
import pytest

from italy_power.metrics import evening_peak


def _mix_day(area="IT"):
    ts = pd.date_range("2025-09-02 00:00", periods=24, freq="1h", tz="Europe/Rome").tz_convert("UTC")
    hours = range(24)
    return pd.DataFrame({
        "area": area, "timestamp": ts,
        "load_mw": [1000.0] * 24,
        "solar_mw": [500.0 if 10 <= h <= 16 else 0.0 for h in hours],
        "wind_mw": [0.0] * 24,
        "gas_mw": [400.0] * 24,
        "fossil_mw": [520.0 if h == 19 else 400.0 for h in hours],
        "battery_mw": [30.0 if h == 19 else 0.0 for h in hours],
        "battery_charge_mw": [20.0 if h == 13 else 0.0 for h in hours],
    })


def test_evening_peak_daily_and_summary() -> None:
    daily = evening_peak.evening_peak_daily(_mix_day())
    assert len(daily) == 1
    out = evening_peak.evening_summary(daily, ["area"]).iloc[0]
    assert out["fossil_share_of_demand"] == pytest.approx(0.52)
    assert out["battery_share_of_demand"] == pytest.approx(0.03)
    assert out["battery_gw"] == pytest.approx(0.03)


def test_daily_profile_means_by_hour() -> None:
    prof = evening_peak.daily_profile(_mix_day(), ["area"]).set_index("local_hour")
    assert prof.loc[13, "battery_charge_mw"] == 20.0
    assert prof.loc[12, "solar_mw"] == 500.0


def test_evening_ramp() -> None:
    ramp = evening_peak.evening_ramp(_mix_day()).iloc[0]
    # net load: 500 during 10-16, 1000 otherwise; trough at 10 (first min), peak at 17 (first max in 16-22)
    assert ramp["trough_mw"] == 500.0
    assert ramp["peak_mw"] == 1000.0
    assert ramp["ramp_mw_per_hour"] == pytest.approx(500.0 / 7)
```

- [ ] **Step 2: Run to verify failure** → FAIL.

- [ ] **Step 3: Implement** — `src/italy_power/metrics/evening_peak.py`

```python
"""Evening peak: fossil and battery shares of demand, daily profiles, evening ramp."""

from __future__ import annotations

import pandas as pd

from italy_power.metrics.common import add_local_time

EVENING_HOUR = 19
TROUGH_HOURS = range(10, 17)
PEAK_HOURS = range(16, 23)
PROFILE_COLUMNS = ["load_mw", "solar_mw", "wind_mw", "gas_mw", "fossil_mw", "battery_mw",
                   "battery_charge_mw"]


def evening_peak_daily(mix: pd.DataFrame) -> pd.DataFrame:
    df = add_local_time(mix)
    df = df[df["local_hour"] == EVENING_HOUR]
    return df[["area", "local_date", "month", "load_mw", "fossil_mw", "battery_mw"]].reset_index(drop=True)


def evening_summary(daily: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    agg = daily.groupby(by, as_index=False).agg(
        days=("local_date", "nunique"), load=("load_mw", "sum"), fossil=("fossil_mw", "sum"),
        battery=("battery_mw", "sum"), battery_mean=("battery_mw", "mean"))
    agg["fossil_share_of_demand"] = agg["fossil"] / agg["load"]
    agg["battery_share_of_demand"] = agg["battery"] / agg["load"]
    agg["battery_gw"] = agg["battery_mean"] / 1000
    return agg[[*by, "days", "fossil_share_of_demand", "battery_share_of_demand", "battery_gw"]]


def daily_profile(mix: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    df = add_local_time(mix)
    return df.groupby([*by, "local_hour"], as_index=False)[PROFILE_COLUMNS].mean()


def evening_ramp(mix: pd.DataFrame) -> pd.DataFrame:
    df = add_local_time(mix)
    df["net_load_mw"] = df["load_mw"] - df["solar_mw"] - df["wind_mw"]
    rows = []
    for (area, day), g in df.groupby(["area", "local_date"]):
        trough = g[g["local_hour"].isin(TROUGH_HOURS)]
        peak = g[g["local_hour"].isin(PEAK_HOURS)]
        if trough.empty or peak.empty:
            continue
        t = trough.loc[trough["net_load_mw"].idxmin()]
        p = peak.loc[peak["net_load_mw"].idxmax()]
        hours = max(1, int(p["local_hour"]) - int(t["local_hour"]))
        rows.append({"area": area, "local_date": day, "trough_mw": t["net_load_mw"],
                     "peak_mw": p["net_load_mw"],
                     "ramp_mw_per_hour": (p["net_load_mw"] - t["net_load_mw"]) / hours})
    return pd.DataFrame(rows, columns=["area", "local_date", "trough_mw", "peak_mw", "ramp_mw_per_hour"])
```

- [ ] **Step 4: Run the tests** → `3 passed`.
- [ ] **Step 5: Commit** — `git commit -m "feat: add evening peak, daily profile and ramp metrics"`.

---

### Task 8: Daily spread and battery arbitrage (M6, §6.1 A3)

**Files:**
- Create: `src/italy_power/metrics/spread.py`, `tests/metrics/test_spread.py`

**Interfaces:**
- Consumes: hourly price table, mix table, `common.add_local_time`
- Produces:
  - `TOP_N = 7`, `MIN_HOURS = 20`, `ROUND_TRIP = 0.85`, `DURATIONS = (2, 4)`, `MACSE_CYCLES = 200`
  - `daily_spread(prices) -> DataFrame[area, local_date, month, hours, spread_eur_mwh, arbitrage_2h_eur_mw, arbitrage_4h_eur_mw]` — arbitrage value per MW per day = `0.85 × sum(top d) − sum(bottom d)`; days with fewer than 20 hourly prices skipped
  - `profitable_days(daily, by) -> DataFrame[*by, days, profitable_2h, profitable_4h, annual_value_2h_eur_mw, annual_value_4h_eur_mw]` (profitable = value > 0; annual value = sum of positive daily values)
  - `with_solar_share(daily, mix) -> daily + solar_share_daily` (daily sum of solar_mw / daily sum of total_generation_mw per area)

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_spread.py`

```python
import pandas as pd
import pytest

from italy_power.metrics import spread


def _day(values, area="IT", day="2025-06-02"):
    ts = pd.date_range(f"{day} 00:00", periods=len(values), freq="1h", tz="Europe/Rome").tz_convert("UTC")
    return pd.DataFrame({"area": area, "timestamp": ts, "price_eur_mwh": values})


def test_daily_spread_top_and_bottom_seven() -> None:
    out = spread.daily_spread(_day([float(v) for v in range(1, 25)])).iloc[0]
    assert out["spread_eur_mwh"] == pytest.approx(21.0 - 4.0)
    assert out["arbitrage_2h_eur_mw"] == pytest.approx(0.85 * (24 + 23) - (1 + 2))
    assert out["arbitrage_4h_eur_mw"] == pytest.approx(0.85 * (24 + 23 + 22 + 21) - (1 + 2 + 3 + 4))


def test_short_days_are_skipped() -> None:
    assert spread.daily_spread(_day([10.0] * 12)).empty


def test_profitable_days() -> None:
    daily = pd.concat([
        spread.daily_spread(_day([float(v) for v in range(1, 25)], day="2025-06-02")),
        spread.daily_spread(_day([50.0] * 24, day="2025-06-03")),
    ])
    out = spread.profitable_days(daily, ["area"]).iloc[0]
    assert out["days"] == 2
    assert out["profitable_2h"] == 1
    assert out["annual_value_2h_eur_mw"] == pytest.approx(0.85 * 47 - 3)


def test_with_solar_share() -> None:
    daily = spread.daily_spread(_day([float(v) for v in range(1, 25)]))
    ts = _day([0.0] * 24)["timestamp"]
    mix = pd.DataFrame({"area": "IT", "timestamp": ts, "solar_mw": 100.0, "total_generation_mw": 400.0})
    out = spread.with_solar_share(daily, mix)
    assert out["solar_share_daily"].iloc[0] == pytest.approx(0.25)
```

- [ ] **Step 2: Run to verify failure** → FAIL.

- [ ] **Step 3: Implement** — `src/italy_power/metrics/spread.py`

```python
"""Daily price spread (Ember's storage analysis) and an upper-bound battery arbitrage value."""

from __future__ import annotations

import numpy as np
import pandas as pd

from italy_power.metrics.common import add_local_time

TOP_N = 7
MIN_HOURS = 20
ROUND_TRIP = 0.85
DURATIONS = (2, 4)
MACSE_CYCLES = 200


def _day_values(prices: np.ndarray) -> dict[str, float]:
    s = np.sort(prices)
    out = {"spread_eur_mwh": float(s[-TOP_N:].mean() - s[:TOP_N].mean())}
    for d in DURATIONS:
        out[f"arbitrage_{d}h_eur_mw"] = float(ROUND_TRIP * s[-d:].sum() - s[:d].sum())
    return out


def daily_spread(prices: pd.DataFrame) -> pd.DataFrame:
    df = add_local_time(prices)
    rows = []
    for (area, day, month), g in df.groupby(["area", "local_date", "month"]):
        values = g["price_eur_mwh"].dropna().to_numpy()
        if len(values) < MIN_HOURS:
            continue
        rows.append({"area": area, "local_date": day, "month": month, "hours": len(values),
                     **_day_values(values)})
    cols = ["area", "local_date", "month", "hours", "spread_eur_mwh",
            *[f"arbitrage_{d}h_eur_mw" for d in DURATIONS]]
    return pd.DataFrame(rows, columns=cols)


def profitable_days(daily: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    work = daily.copy()
    aggs: dict[str, tuple[str, str]] = {"days": ("local_date", "nunique")}
    for d in DURATIONS:
        col = f"arbitrage_{d}h_eur_mw"
        work[f"profitable_{d}h"] = work[col] > 0
        work[f"positive_{d}h"] = work[col].clip(lower=0)
        aggs[f"profitable_{d}h"] = (f"profitable_{d}h", "sum")
        aggs[f"annual_value_{d}h_eur_mw"] = (f"positive_{d}h", "sum")
    return work.groupby(by, as_index=False).agg(**aggs)


def with_solar_share(daily: pd.DataFrame, mix: pd.DataFrame) -> pd.DataFrame:
    m = add_local_time(mix)
    share = m.groupby(["area", "local_date"], as_index=False)[["solar_mw", "total_generation_mw"]].sum()
    share["solar_share_daily"] = share["solar_mw"] / share["total_generation_mw"].where(
        share["total_generation_mw"] > 0)
    return daily.merge(share[["area", "local_date", "solar_share_daily"]],
                       on=["area", "local_date"], how="left")
```

- [ ] **Step 4: Run the tests** → `4 passed`.
- [ ] **Step 5: Commit** — `git commit -m "feat: add daily spread and battery arbitrage metrics"`.

---

### Task 9: Metric tables build and CLI command

**Files:**
- Create: `src/italy_power/metrics/build.py`, `tests/metrics/test_build.py`
- Modify: `src/italy_power/pipeline.py` (add `metrics`), `src/italy_power/cli.py` (add `metrics` command; `all` runs it after `build`), `tests/test_cli.py` (update `test_all_runs_steps_in_order`)

**Interfaces:**
- Consumes: `transform.tables.read_table`, interim `gas_daily.parquet` / `carbon_daily.parquet`, raw World Bank + ECB parquet (for the monthly-gas sensitivity) via `transform.fuels.worldbank_monthly_eur`; all metric modules
- Produces (`data/processed/metrics/<name>.parquet`, one file each):
  - `prices_hourly` (`area, timestamp, price_eur_mwh, load_mw`)
  - `prices_15min` (`area, timestamp, price_eur_mwh, load_mw`)
  - `mix_hourly` (mix table)
  - `gas_cost_daily` (`date, srmc_eur_mwh, gas_source`)
  - `gas_influence_hourly` (`area, timestamp, local_date, local_hour, month, weekend, season, price_eur_mwh, srmc_eur_mwh, gap_eur_mwh, influenced, gas_source`)
  - `gas_influence_15min` (same columns, 15-minute prices)
  - `gas_influence_sensitivity` (`scenario, area, month, intervals, influenced_share`)
  - `daily_spread` (daily spread table + `solar_share_daily`)
  - `evening_peak_daily` (`area, local_date, month, load_mw, fossil_mw, battery_mw`)
  - `evening_ramp_daily` (ramp table)
  - `build.METRIC_TABLES: tuple[str, ...]` (the names above), `build.build_metrics() -> dict[str, int]`, `build.read_metric(name: str) -> pd.DataFrame`
  - `pipeline.metrics() -> dict[str, int]`; CLI `metrics` command; `all` = fetch → validate → build → metrics (replicate added in Task 10)

- [ ] **Step 1: Write the failing test** — `tests/metrics/test_build.py`

```python
import pandas as pd

from italy_power import config, paths, storage
from italy_power.metrics import build
from italy_power.transform import tables


def _write_processed() -> None:
    ts = pd.date_range("2026-03-02 00:00", periods=24, freq="1h", tz="Europe/Rome").tz_convert("UTC")
    zones = list(config.ITALIAN_ZONES)
    prices = pd.DataFrame([{"area": z, "timestamp": t, "resolution_minutes": 60,
                            "price_eur_mwh": 100.0 + i} for z in zones + ["ES"] for i, t in enumerate(ts)])
    load = pd.DataFrame([{"area": z, "timestamp": t, "resolution_minutes": 60, "load_mw": 1000.0}
                         for z in zones + ["IT", "ES"] for t in ts])
    gen = pd.DataFrame([{"area": a, "timestamp": t, "resolution_minutes": 60, "psr_type": p,
                         "direction": "generation", "mw": 500.0}
                        for a in ["IT", "ES"] for t in ts for p in ("Solar", "Fossil Gas")])
    tables.write_partitioned(prices, "prices")
    tables.write_partitioned(load, "load")
    tables.write_partitioned(gen, "generation")
    day = pd.to_datetime(["2026-03-02"])
    storage.write_parquet(pd.DataFrame({"date": day, "ttf_eur_mwh": [40.0], "gas_source": ["eex_ngp"]}),
                          paths.interim_dir() / "gas_daily.parquet")
    storage.write_parquet(pd.DataFrame({"date": day, "eua_eur_t": [80.0],
                                        "carbon_source": ["eex_auction"]}),
                          paths.interim_dir() / "carbon_daily.parquet")
    storage.write_parquet(pd.DataFrame({"month": [pd.Timestamp("2026-03-01")], "usd_per_mmbtu": [12.0]}),
                          paths.raw_dir() / "worldbank" / "natural_gas_europe.parquet")
    storage.write_parquet(pd.DataFrame({"date": day, "usd_per_eur": [1.1]}),
                          paths.raw_dir() / "ecb" / "usd_eur.parquet")


def test_build_metrics_writes_every_table() -> None:
    _write_processed()
    rows = build.build_metrics()
    assert set(rows) == set(build.METRIC_TABLES)
    for name in build.METRIC_TABLES:
        assert (paths.processed_dir() / "metrics" / f"{name}.parquet").exists()
    hourly = build.read_metric("prices_hourly")
    assert "IT" in set(hourly["area"])
    # SRMC = 40/0.5 + 0.37*80 + 2 = 111.6; prices 100..123 -> hours 12..23 are influenced
    influence = build.read_metric("gas_influence_hourly")
    it = influence[influence["area"] == "IT"]
    assert it["influenced"].sum() == 12
    cost = build.read_metric("gas_cost_daily")
    assert set(cost.columns) == {"date", "srmc_eur_mwh", "gas_source"}  # no raw EEX values
```

Add to `tests/test_cli.py` — update the order test: `monkeypatch.setattr(pipeline, "metrics", lambda: steps.append("metrics") or {})` and expect `[..., "validate", "build", "metrics"]`.

- [ ] **Step 2: Run to verify failure** → FAIL.

- [ ] **Step 3: Implement** — `src/italy_power/metrics/build.py`

```python
"""Build the metric tables used by the dashboard and the replication report."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from italy_power import paths, storage
from italy_power.metrics import evening_peak, gas_influence, mix, prices, spread
from italy_power.metrics.gas_cost import gas_power_cost
from italy_power.transform import tables
from italy_power.transform.fuels import worldbank_monthly_eur

METRIC_TABLES: tuple[str, ...] = (
    "prices_hourly", "prices_15min", "mix_hourly", "gas_cost_daily", "gas_influence_hourly",
    "gas_influence_15min", "gas_influence_sensitivity", "daily_spread", "evening_peak_daily",
    "evening_ramp_daily",
)
_FLAG_COLUMNS = ["area", "timestamp", "local_date", "local_hour", "month", "weekend", "season",
                 "price_eur_mwh", "srmc_eur_mwh", "gap_eur_mwh", "influenced", "gas_source"]


def _metrics_dir() -> Path:
    return paths.processed_dir() / "metrics"


def read_metric(name: str) -> pd.DataFrame:
    return pd.read_parquet(_metrics_dir() / f"{name}.parquet")


def build_metrics() -> dict[str, int]:
    price_t, load_t, gen_t = (tables.read_table(t) for t in ("prices", "load", "generation"))
    gas = pd.read_parquet(paths.interim_dir() / "gas_daily.parquet")
    carbon = pd.read_parquet(paths.interim_dir() / "carbon_daily.parquet")
    wb = pd.read_parquet(paths.raw_dir() / "worldbank" / "natural_gas_europe.parquet")
    fx = pd.read_parquet(paths.raw_dir() / "ecb" / "usd_eur.parquet")

    hourly = prices.hourly_prices(price_t, load_t)
    quarter = prices.quarter_hour_prices(price_t, load_t)
    mix_h = mix.generation_mix(gen_t, load_t)
    cost = gas_power_cost(gas, carbon)
    flags_h = gas_influence.flag_intervals(hourly, cost)[_FLAG_COLUMNS]
    flags_q = gas_influence.flag_intervals(quarter, cost)[_FLAG_COLUMNS]
    sens = gas_influence.sensitivity(hourly, gas, carbon, worldbank_monthly_eur(wb, fx),
                                     ["area", "month"])
    daily = spread.with_solar_share(spread.daily_spread(hourly), mix_h)

    out = {
        "prices_hourly": hourly, "prices_15min": quarter, "mix_hourly": mix_h,
        "gas_cost_daily": cost, "gas_influence_hourly": flags_h, "gas_influence_15min": flags_q,
        "gas_influence_sensitivity": sens, "daily_spread": daily,
        "evening_peak_daily": evening_peak.evening_peak_daily(mix_h),
        "evening_ramp_daily": evening_peak.evening_ramp(mix_h),
    }
    for name, df in out.items():
        storage.write_parquet(df.reset_index(drop=True), _metrics_dir() / f"{name}.parquet")
    return {name: len(df) for name, df in out.items()}
```
`pipeline.py`: add
```python
def metrics() -> dict[str, int]:
    return build_metrics()
```
(import `from italy_power.metrics.build import build_metrics`).

`cli.py`: add command
```python
@app.command("metrics")
def metrics_cmd() -> None:
    """Compute metric tables from processed data."""
    typer.echo(f"[metrics] {pipeline.metrics()}")
```
and call `metrics_cmd()` at the end of `run_all`.

- [ ] **Step 4: Run tests, lint, types** — full suite + ruff check + ruff format --check + mypy; all clean.
- [ ] **Step 5: Commit** — `git commit -m "feat: build metric tables and add metrics command"`.

---

### Task 10: Replication report

**Files:**
- Create: `src/italy_power/replication.py`, `tests/test_replication.py`
- Modify: `src/italy_power/pipeline.py`, `src/italy_power/cli.py` (`replicate` command; `all` runs it after `metrics`), `tests/test_cli.py`

**Interfaces:**
- Consumes: `metrics.build.read_metric`, metric functions (`prices.average_price`, `spread.daily_spread` output, `evening_peak.evening_summary`, `gas_influence.share`)
- Produces:
  - `Benchmark` frozen dataclass: `id, description, ember_value: float, unit: str, tolerance: float, source: str, note: str`
  - `BENCHMARKS: tuple[Benchmark, ...]` — R1–R9 from spec §6 (R6 and R9 split in two rows each: `R6a` H1 2025, `R6b` H1 2026, `R9a` Italy, `R9b` Spain)
  - `compute(benchmark_id: str) -> float | None` (None when the data needed is missing)
  - `run_replication() -> list[dict[str, object]]` → each row: `id, description, ember_value, our_value, difference, tolerance, unit, status ("match"|"deviation"|"not_available"), source, note`; writes `reports/replication.json` (`generated_at`, `results`)
  - `pipeline.replicate()`, CLI `replicate`

Benchmark definitions (values, tolerances and sources are binding):

| id | description | Ember value | unit | tol | how we compute |
|---|---|---|---|---|---|
| R1 | Italy daily spread 2024 | 46 | €/MWh | 3 | mean `spread_eur_mwh` of `daily_spread` area IT, local dates in 2024 |
| R2 | Italy daily spread 2025 | 48 | €/MWh | 3 | same for 2025 |
| R3 | Italy midday price (11–14h), Sept 2025 | 14 | €/MWh | 3 | simple mean `price_eur_mwh`, `prices_hourly` area IT, local hours 11–13, Sept 2025 |
| R4 | Italy fossil share of evening-peak demand (19–20h), Sept 2025 | 52 | % | 5 | `evening_summary` of `evening_peak_daily` IT, Sept 2025, × 100 |
| R5 | Italy battery discharge 19–20h, Sept 2025 | 1.1 | GW | 0.3 | `battery_gw` from the same summary |
| R6a | Italy battery share of evening-peak demand, H1 2025 | 1.3 | % | 0.5 | `battery_share_of_demand` × 100, Jan–Jun 2025 |
| R6b | same, H1 2026 | 2.8 | % | 0.5 | Jan–Jun 2026 |
| R7 | Italy average price, March 2026 | 143 | €/MWh | 3 | `average_price` (load-weighted) of `prices_hourly` IT, March 2026 |
| R8 | Spain average price, March 2026 | 42 | €/MWh | 3 | same for ES |
| R9a | Italy gas-influenced hours, Jan–May 2026 | 75 | % | 10 | `share` of `gas_influence_hourly` IT, Jan–May 2026, × 100 |
| R9b | Spain gas-influenced hours, Jan–May 2026 | 9 | % | 10 | same for ES |

Sources: R1–R2, R6 → "Ember, Energy storage can help cut Italy's power prices (2026-11-26)"; R3–R5 → "Ember, European Electricity Review 2026, chapter 2"; R7–R9 → "Ember, Renewables shield Spanish consumers from elevated gas prices (2026-06-16)". Notes: R1–R2 "Ember uses GME national price; we use ENTSO-E zonal prices, load-weighted"; R4 "share of demand assumed"; R9 "Ember uses national gas hubs and daily prices; we use TTF (daily from EEX NGP where collected, otherwise World Bank monthly)".

- [ ] **Step 1: Write the failing test** — `tests/test_replication.py`

```python
import json

import pandas as pd

from italy_power import paths, replication, storage


def _write_metric(name: str, df: pd.DataFrame) -> None:
    storage.write_parquet(df, paths.processed_dir() / "metrics" / f"{name}.parquet")


def test_benchmarks_cover_spec_table() -> None:
    ids = [b.id for b in replication.BENCHMARKS]
    assert ids == ["R1", "R2", "R3", "R4", "R5", "R6a", "R6b", "R7", "R8", "R9a", "R9b"]


def test_spread_benchmark_match_and_not_available() -> None:
    days = pd.date_range("2024-01-01", "2024-12-31", freq="D")
    _write_metric("daily_spread", pd.DataFrame({
        "area": "IT", "local_date": days, "month": days.to_period("M").to_timestamp(),
        "hours": 24, "spread_eur_mwh": 47.0, "arbitrage_2h_eur_mw": 0.0,
        "arbitrage_4h_eur_mw": 0.0, "solar_share_daily": 0.2,
    }))
    assert replication.compute("R1") == 47.0
    assert replication.compute("R2") is None  # no 2025 rows


def test_run_replication_writes_report() -> None:
    days = pd.date_range("2024-01-01", "2024-12-31", freq="D")
    _write_metric("daily_spread", pd.DataFrame({
        "area": "IT", "local_date": days, "month": days.to_period("M").to_timestamp(),
        "hours": 24, "spread_eur_mwh": 60.0, "arbitrage_2h_eur_mw": 0.0,
        "arbitrage_4h_eur_mw": 0.0, "solar_share_daily": 0.2,
    }))
    rows = {r["id"]: r for r in replication.run_replication()}
    assert rows["R1"]["status"] == "deviation"
    assert rows["R1"]["difference"] == 14.0
    assert rows["R3"]["status"] == "not_available"
    payload = json.loads((paths.reports_dir() / "replication.json").read_text(encoding="utf-8"))
    assert len(payload["results"]) == 11
```

- [ ] **Step 2: Run to verify failure** → FAIL.

- [ ] **Step 3: Implement** — `src/italy_power/replication.py`

```python
"""Compare our results with figures published by Ember; write reports/replication.json."""

from __future__ import annotations

import json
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
    Benchmark("R1", "Italy daily price spread, 2024", 46, "EUR/MWh", 3, STORAGE_REPORT,
              "Ember uses the GME national price; we use ENTSO-E zonal prices, load-weighted"),
    Benchmark("R2", "Italy daily price spread, 2025", 48, "EUR/MWh", 3, STORAGE_REPORT,
              "as R1"),
    Benchmark("R3", "Italy midday price (11-14h), Sept 2025", 14, "EUR/MWh", 3, EER_2026, ""),
    Benchmark("R4", "Italy fossil share of evening-peak demand (19-20h), Sept 2025", 52, "%", 5,
              EER_2026, "share of demand assumed"),
    Benchmark("R5", "Italy battery discharge at evening peak (19-20h), Sept 2025", 1.1, "GW", 0.3,
              EER_2026, ""),
    Benchmark("R6a", "Italy battery share of evening-peak demand, H1 2025", 1.3, "%", 0.5,
              STORAGE_REPORT, "evening peak taken as 19-20h"),
    Benchmark("R6b", "Italy battery share of evening-peak demand, H1 2026", 2.8, "%", 0.5,
              STORAGE_REPORT, "evening peak taken as 19-20h"),
    Benchmark("R7", "Italy average price, March 2026", 143, "EUR/MWh", 3, SPAIN_2026, ""),
    Benchmark("R8", "Spain average price, March 2026", 42, "EUR/MWh", 3, SPAIN_2026, ""),
    Benchmark("R9a", "Italy gas-influenced hours, Jan-May 2026", 75, "%", 10, SPAIN_2026,
              "Ember uses national gas hubs and daily prices; we use TTF (daily from EEX NGP "
              "where collected, otherwise World Bank monthly)"),
    Benchmark("R9b", "Spain gas-influenced hours, Jan-May 2026", 9, "%", 10, SPAIN_2026,
              "as R9a"),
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
    sel = h[(h["area"] == "IT") & local.dt.hour.isin([11, 12, 13])
            & (local.dt.year == 2025) & (local.dt.month == 9)]
    return None if sel.empty else float(sel["price_eur_mwh"].mean())


def _evening(start: str, end: str, column: str, scale: float) -> float | None:
    d = _safe("evening_peak_daily")
    if d.empty:
        return None
    d = _between(d[d["area"] == "IT"], "local_date", start, end)
    if d.empty:
        return None
    return float(evening_peak.evening_summary(d, ["area"])[column].iloc[0] * scale)


def _average(area: str, start: str, end: str) -> float | None:
    h = _safe("prices_hourly")
    if h.empty:
        return None
    local = h["timestamp"].dt.tz_convert("Europe/Rome").dt.tz_localize(None)
    sel = h[(h["area"] == area) & (local >= pd.Timestamp(start)) & (local < pd.Timestamp(end))]
    return None if sel.empty else float(prices.average_price(sel, ["area"])["price_eur_mwh"].iloc[0])


def _influence(area: str) -> float | None:
    f = _safe("gas_influence_hourly")
    if f.empty:
        return None
    sel = _between(f[f["area"] == area], "local_date", "2026-01-01", "2026-06-01")
    return None if sel.empty else float(gas_influence.share(sel, ["area"])["influenced_share"].iloc[0] * 100)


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
        if value is None:
            status, diff = "not_available", None
        else:
            diff = round(value - b.ember_value, 3)
            status = "match" if abs(diff) <= b.tolerance else "deviation"
        rows.append({**asdict(b), "our_value": None if value is None else round(value, 3),
                     "difference": diff, "status": status})
    payload = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "results": rows}
    path = paths.reports_dir() / "replication.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return rows
```

`pipeline.replicate() -> list[dict[str, object]]` returns `replication.run_replication()`; CLI command `replicate` prints one line per benchmark: `id status our_value vs ember_value unit`; `all` calls it after `metrics`. Update the CLI order test to expect `["fetch"×5, "validate", "build", "metrics", "replicate"]`.

- [ ] **Step 4: Run tests, lint, types** — all clean.
- [ ] **Step 5: Commit** — `git commit -m "feat: add replication report against Ember figures"`.

---

### Task 11: Real run, methodology document

**Files:**
- Create: `docs/methodology.md`, `data/processed/metrics/*.parquet` (generated), `reports/replication.json` (generated)
- Modify: `README.md`, `CHANGELOG.md`, `docs/data-dictionary.md` (metric tables)

- [ ] **Step 1: Run** `uv run python -m italy_power metrics` then `uv run python -m italy_power replicate`. Record the replication table in the report file.
- [ ] **Step 2: Investigate every `deviation`.** For each: check the computation against the benchmark definition (period, area, hours, units). Fix real bugs with a test (separate `fix:` commit). If the deviation comes from a known methodological difference (sources, gas hub, monthly gas), explain it in the methodology; never tune a computation to hit Ember's number.
- [ ] **Step 3: Write `docs/methodology.md`** with sections: Data sources (link to data-sources.md); Time handling (UTC storage, local hours, 15-minute switch, DST); Italian national price; Generation categories; Gas power cost; Gas influence (definition, limitations: no coal condition, TTF for every country, monthly gas before EEX NGP history); Gas hours vs solar hours; Evening peak; Daily spread and battery arbitrage (upper bound, perfect foresight); Replication of Ember figures (table from `reports/replication.json` with explanations); Limitations; Disclosure of AI use ("Code written with Claude Code under the author's direction; every function is covered by tests; results checked against published figures (replication table) and against independent sources (cross-source gas check)").
- [ ] **Step 4: Update** `docs/data-dictionary.md` (one table per metric table), README (link to methodology and replication), CHANGELOG.
- [ ] **Step 5: Check sizes** of `data/processed/metrics` (each file < 20 MB; use zstd if larger).
- [ ] **Step 6: Commit** — `git add docs README.md CHANGELOG.md data/processed/metrics reports/replication.json` (verify no raw/interim/.env staged) and `git commit -m "docs: add methodology and first replication results"`.
