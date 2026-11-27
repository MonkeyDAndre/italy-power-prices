# Plan 1 — Repository foundation and data pipeline

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A professional, tested Python package that downloads all data sources (ENTSO-E, World Bank, ECB, EEX auctions, EEX NGP TTF), validates them, and builds the processed tables the metrics and dashboard will use.

**Architecture:** One connector per source writes immutable raw files under `data/raw/`. A validation layer checks raw data and writes `reports/quality.json`. A build step harmonises everything into Parquet tables: public-safe tables in `data/processed/` (committed) and restricted-source tables in `data/interim/` (git-ignored). A Typer CLI (`italy-power`) orchestrates the steps.

**Tech Stack:** Python ≥ 3.12 (local: system Python 3.14), uv, pandas 2.3, pyarrow, entsoe-py 1.x, requests, openpyxl, pandera, Typer, python-dotenv; pytest, ruff, mypy, pre-commit, GitHub Actions.

**Spec:** `docs/design/2026-11-27-design.md`

This is plan 1 of 3. Plan 2: metrics and replication. Plan 3: dashboard and weekly refresh.

## Global Constraints

- Python `>=3.12`; uv must use the **system** interpreter (`python-preference = "only-system"`): Windows App Control blocks uv-managed Python builds on this machine.
- `pandas>=2.3,<3`.
- Period starts `2024-01-01`; timestamps stored in **UTC**; local hour windows use `Europe/Rome`.
- Italian zones: `IT_NORD, IT_CNOR, IT_CSUD, IT_SUD, IT_CALA, IT_SICI, IT_SARD`; Italy `IT`; neighbours `ES, FR, DE_LU, AT, CH, SI, GR`.
- No GME data anywhere. Never use the names "PUN" or "IG Index".
- Restricted sources (EEX, ICE) only feed `data/interim/` (git-ignored); their raw values are never committed or exported.
- Raw data (`data/raw/`) is never committed. The ENTSO-E token is read only from the `ENTSOE_API_KEY` environment variable (`.env`).
- Tests never call the network. Tests that would are marked `network` and excluded in CI.
- Commits use Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `ci:`).
- All commands run from the repository root `C:\Users\carmi\Projects\italy-power-prices`.

## File structure (created by this plan)

```
pyproject.toml, uv.lock, .pre-commit-config.yaml, .gitattributes, .env.example
README.md, LICENSE, CHANGELOG.md
.github/workflows/ci.yml
src/italy_power/
  __init__.py
  paths.py           data/report directory resolution (env-overridable for tests)
  config.py          areas, datasets, period, URLs, thresholds, physical constants
  timeutils.py       local-day bounds, interval resolution inference
  storage.py         raw paths, monthly chunks, resume logic, Parquet IO, fetch log
  http.py            HTTP session with retries, generic retry helper
  sources/
    __init__.py
    entsoe.py        prices, load, generation per area and month
    worldbank.py     monthly "Natural gas, Europe"
    ecb.py           daily USD/EUR reference rate
    eex_auctions.py  EUA primary auction clearing prices
    eex_ngp.py       TTF Neutral Gas Price, accumulated history
  validation/
    __init__.py
    checks.py        individual checks -> CheckResult
    schemas.py       pandera schemas of raw tables
    report.py        JSON report, failure lookup
    run.py           runs all checks over the raw data
  transform/
    __init__.py
    tables.py        processed electricity tables (yearly Parquet partitions)
    fuels.py         interim daily gas and carbon tables
  pipeline.py        orchestration used by the CLI
  cli.py             Typer CLI
tests/
  conftest.py
  test_config.py, test_timeutils.py, test_storage.py, test_http.py
  sources/test_entsoe.py, test_worldbank.py, test_ecb.py, test_eex_auctions.py, test_eex_ngp.py
  validation/test_checks.py, test_run.py
  transform/test_tables.py, test_fuels.py
  test_cli.py
docs/data-sources.md, docs/data-dictionary.md, docs/adr/0001..0004
```

---

### Task 1: Project scaffolding, tooling and CI

**Files:**
- Create: `pyproject.toml`, `.gitattributes`, `.env.example`, `.pre-commit-config.yaml`, `README.md`, `LICENSE`, `CHANGELOG.md`, `.github/workflows/ci.yml`, `src/italy_power/__init__.py`, `tests/test_package.py`
- Modify: `.gitignore` (add `data/interim/`)

**Interfaces:**
- Produces: installable package `italy_power` with `__version__ = "0.1.0"`; console script `italy-power = "italy_power.cli:app"` (cli created in Task 13).

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "italy-power"
version = "0.1.0"
description = "Reproducible analysis of Italian electricity prices: gas influence, solar hours and the evening peak."
readme = "README.md"
requires-python = ">=3.12"
license = "MIT"
authors = [{ name = "Andrea Terracciano" }]
dependencies = [
    "entsoe-py>=1.0",
    "pandas>=2.3,<3",
    "pyarrow>=17",
    "requests>=2.32",
    "openpyxl>=3.1",
    "pandera>=0.22",
    "typer>=0.12",
    "python-dotenv>=1.0",
]

[project.scripts]
italy-power = "italy_power.cli:app"

[dependency-groups]
dev = [
    "pytest>=8",
    "pytest-cov>=5",
    "ruff>=0.8",
    "mypy>=1.13",
    "pre-commit>=4",
    "types-requests",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/italy_power"]

[tool.uv]
python-preference = "only-system"

[tool.ruff]
line-length = 100
target-version = "py312"
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM", "PL", "PD", "PT", "RUF"]
ignore = ["PLR0913", "PLR2004", "PD901"]

[tool.mypy]
python_version = "3.12"
files = ["src"]
ignore_missing_imports = true
disallow_untyped_defs = true
warn_unused_ignores = true

[tool.pytest.ini_options]
addopts = "-ra --strict-markers"
testpaths = ["tests"]
markers = ["network: tests that call real APIs (never run in CI)"]
```

- [ ] **Step 2: Write the small project files**

`.gitattributes`:
```
* text=auto eol=lf
*.parquet binary
*.xlsx binary
*.zip binary
```

`.env.example`:
```
# Copy to .env and fill in. Never commit .env.
ENTSOE_API_KEY=your-entsoe-token
```

`LICENSE`: the standard MIT licence text with `Copyright (c) 2026 Andrea Terracciano`.

`CHANGELOG.md`:
```markdown
# Changelog

All notable changes to this project are documented here. Format based on Keep a Changelog.

## [Unreleased]
### Added
- Project scaffolding, tooling and CI.
```

`README.md` (expanded in Task 14):
```markdown
# Italy's power prices: gas influence, solar hours and the evening peak

Reproducible analysis of Italian electricity prices from public data, following and extending
the methods of published energy think-tank analyses.

> Personal project, not affiliated with or endorsed by any employer. Uses only public data.

## Quick start

    uv sync
    copy .env.example .env   # then add your ENTSO-E token
    uv run italy-power all

## Development

    uv run pytest
    uv run ruff check . ; uv run ruff format --check . ; uv run mypy
```

Append to `.gitignore` under "Data":
```
data/interim/
```

`src/italy_power/__init__.py`:
```python
"""Italy power prices: data pipeline, metrics and dashboard."""

__version__ = "0.1.0"
```

- [ ] **Step 3: Write the smoke test** — `tests/test_package.py`

```python
import italy_power


def test_version_is_set() -> None:
    assert italy_power.__version__ == "0.1.0"
```

- [ ] **Step 4: Install and run the test**

Run: `uv sync` then `uv run pytest -q`
Expected: uv uses `Python314\python.exe`, creates `.venv` and `uv.lock`; `1 passed`.
If uv reports it cannot find a system interpreter, run `uv python pin C:\Users\carmi\AppData\Local\Programs\Python\Python314\python.exe`.

- [ ] **Step 5: Pre-commit and CI config**

`.pre-commit-config.yaml`:
```yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v5.0.0
    hooks:
      - id: end-of-file-fixer
      - id: trailing-whitespace
      - id: check-yaml
      - id: check-added-large-files
        args: ["--maxkb=20000"]
      - id: detect-private-key
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.8.0
    hooks:
      - id: ruff
        args: ["--fix"]
      - id: ruff-format
  - repo: local
    hooks:
      - id: mypy
        name: mypy
        entry: uv run mypy
        language: system
        pass_filenames: false
        types: [python]
```

`.github/workflows/ci.yml`:
```yaml
name: CI

on:
  push:
  pull_request:

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.12", "3.14"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - uses: astral-sh/setup-uv@v6
      - run: uv sync --locked
      - run: uv run ruff check .
      - run: uv run ruff format --check .
      - run: uv run mypy
      - run: uv run pytest -m "not network" --cov=italy_power --cov-report=term-missing
```

Run: `uv run pre-commit autoupdate` then `uv run pre-commit install` then `uv run pre-commit run --all-files`
Expected: hook revisions updated to current versions; all hooks pass (fixers may modify files on first run; re-run until clean).

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "chore: scaffold package, tooling and CI"
```
Expected: `git status` shows `.env` is NOT staged.

---

### Task 2: Paths and configuration

**Files:**
- Create: `src/italy_power/paths.py`, `src/italy_power/config.py`, `tests/conftest.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `paths.data_dir() -> Path`, `paths.raw_dir()`, `paths.interim_dir()`, `paths.processed_dir()`, `paths.reports_dir()` (env overrides `ITALY_POWER_DATA_DIR`, `ITALY_POWER_REPORTS_DIR`)
  - `config.START_DATE: date`, `config.LOCAL_TZ: str`, `config.ITALIAN_ZONES`, `config.ITALY`, `config.NEIGHBOURS`
  - `config.EntsoeDataset(name: str, areas: tuple[str, ...])`, `config.ENTSOE_DATASETS: tuple[EntsoeDataset, ...]` with names `"day_ahead_prices"`, `"load"`, `"generation"`
  - URLs: `WORLD_BANK_CMO_MONTHLY_URL`, `ECB_USD_EUR_URL` (format field `{start}`), `EEX_AUCTIONS_YEAR_URL` (format field `{year}`), `EEX_AUCTIONS_ARCHIVE_URL`, `EEX_NGP_TTF_URL`
  - thresholds: `PRICE_RANGE`, `LOAD_RANGE_MW`, `GENERATION_RANGE_MW`, `MISSING_FAIL_SHARE`, `ZONAL_LOAD_TOLERANCE`, `GAS_CROSS_CHECK_TOLERANCE`
  - constant `MWH_PER_MMBTU = 0.293071`

- [ ] **Step 1: Write the failing test** — `tests/test_config.py`

```python
from datetime import date

from italy_power import config, paths


def test_period_and_timezone() -> None:
    assert config.START_DATE == date(2024, 1, 1)
    assert config.LOCAL_TZ == "Europe/Rome"


def test_seven_italian_zones() -> None:
    assert config.ITALIAN_ZONES == (
        "IT_NORD", "IT_CNOR", "IT_CSUD", "IT_SUD", "IT_CALA", "IT_SICI", "IT_SARD",
    )


def test_datasets_cover_expected_areas() -> None:
    by_name = {d.name: d for d in config.ENTSOE_DATASETS}
    assert set(by_name) == {"day_ahead_prices", "load", "generation"}
    assert set(config.ITALIAN_ZONES) | set(config.NEIGHBOURS) == set(by_name["day_ahead_prices"].areas)
    for name in ("load", "generation"):
        assert by_name[name].areas == (config.ITALY, *config.ITALIAN_ZONES, "ES")


def test_paths_follow_env_override(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ITALY_POWER_DATA_DIR", str(tmp_path))
    assert paths.raw_dir() == tmp_path / "raw"
    assert paths.interim_dir() == tmp_path / "interim"
    assert paths.processed_dir() == tmp_path / "processed"


def test_energy_conversion_constant() -> None:
    assert abs(config.MWH_PER_MMBTU - 0.293071) < 1e-9
```

- [ ] **Step 2: Run it to verify it fails**

Run: `uv run pytest tests/test_config.py -q`
Expected: FAIL — `ImportError: cannot import name 'config'`.

- [ ] **Step 3: Implement** — `src/italy_power/paths.py`

```python
"""Directory layout. Environment variables override the defaults (used by tests)."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    return Path(os.environ.get("ITALY_POWER_DATA_DIR", PROJECT_ROOT / "data"))


def raw_dir() -> Path:
    return data_dir() / "raw"


def interim_dir() -> Path:
    return data_dir() / "interim"


def processed_dir() -> Path:
    return data_dir() / "processed"


def reports_dir() -> Path:
    return Path(os.environ.get("ITALY_POWER_REPORTS_DIR", PROJECT_ROOT / "reports"))
```

`src/italy_power/config.py`:
```python
"""Project-wide configuration: areas, datasets, sources, thresholds and constants."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

START_DATE = date(2024, 1, 1)
LOCAL_TZ = "Europe/Rome"

ITALIAN_ZONES: tuple[str, ...] = (
    "IT_NORD", "IT_CNOR", "IT_CSUD", "IT_SUD", "IT_CALA", "IT_SICI", "IT_SARD",
)
ITALY = "IT"
NEIGHBOURS: tuple[str, ...] = ("ES", "FR", "DE_LU", "AT", "CH", "SI", "GR")


@dataclass(frozen=True)
class EntsoeDataset:
    name: str
    areas: tuple[str, ...]


ENTSOE_DATASETS: tuple[EntsoeDataset, ...] = (
    EntsoeDataset("day_ahead_prices", ITALIAN_ZONES + NEIGHBOURS),
    EntsoeDataset("load", (ITALY, *ITALIAN_ZONES, "ES")),
    EntsoeDataset("generation", (ITALY, *ITALIAN_ZONES, "ES")),
)

# Source URLs. The World Bank file name carries a document id that may change when the
# Pink Sheet is republished; the connector fails loudly if the download is not an XLSX.
WORLD_BANK_CMO_MONTHLY_URL = (
    "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/"
    "related/CMO-Historical-Data-Monthly.xlsx"
)
ECB_USD_EUR_URL = (
    "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A"
    "?format=csvdata&startPeriod={start}"
)
EEX_AUCTIONS_YEAR_URL = (
    "https://public.eex-group.com/eex/eua-auction-report/"
    "emission-spot-primary-market-auction-report-{year}-data.xlsx"
)
EEX_AUCTIONS_ARCHIVE_URL = (
    "https://www.eex.com/fileadmin/EEX/Downloads/Markets/Environmentals/"
    "EUA_Emission_Spot_Primary_Market_Auction_Report/Archive_Reports/"
    "emission-spot-primary-market-auction-report-2012-2025-data.zip"
)
EEX_NGP_TTF_URL = "https://gasandregistry.eex.com/Gas/NGP/TTF_NGP_60_Days.csv"

# Validation thresholds (plausibility bounds, not market rules).
PRICE_RANGE = (-500.0, 5000.0)  # EUR/MWh
LOAD_RANGE_MW = (0.0, 80_000.0)
GENERATION_RANGE_MW = (0.0, 80_000.0)
MISSING_FAIL_SHARE = 0.01  # more than 1 % of expected intervals missing -> fail
ZONAL_LOAD_TOLERANCE = 0.03  # median relative gap between sum of zones and Italy
GAS_CROSS_CHECK_TOLERANCE = 0.10  # relative gap between monthly averages of two gas sources

MWH_PER_MMBTU = 0.293071
```

`tests/conftest.py`:
```python
import pytest


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    """Every test writes into its own temporary data and reports directories."""
    monkeypatch.setenv("ITALY_POWER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ITALY_POWER_REPORTS_DIR", str(tmp_path / "reports"))
    return tmp_path
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_config.py -q`
Expected: `5 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/paths.py src/italy_power/config.py tests/conftest.py tests/test_config.py
git commit -m "feat: add project paths and configuration"
```

---

### Task 3: Time utilities (local days, DST, resolution)

**Files:**
- Create: `src/italy_power/timeutils.py`, `tests/test_timeutils.py`

**Interfaces:**
- Consumes: `config.LOCAL_TZ`
- Produces:
  - `local_day_bounds(day: date, tz: str = LOCAL_TZ) -> tuple[pd.Timestamp, pd.Timestamp]`
  - `hours_in_local_day(day: date, tz: str = LOCAL_TZ) -> float` (23, 24 or 25)
  - `add_resolution(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame` — adds int column `resolution_minutes` (mode of interval spacing per group and local day; default 60); input needs a tz-aware `timestamp` column

- [ ] **Step 1: Write the failing test** — `tests/test_timeutils.py`

```python
from datetime import date

import pandas as pd

from italy_power.timeutils import add_resolution, hours_in_local_day, local_day_bounds


def test_dst_days_have_23_and_25_hours() -> None:
    assert hours_in_local_day(date(2025, 3, 30)) == 23
    assert hours_in_local_day(date(2025, 10, 26)) == 25
    assert hours_in_local_day(date(2025, 6, 1)) == 24


def test_local_day_bounds_are_local_midnights() -> None:
    start, end = local_day_bounds(date(2025, 10, 26))
    assert start == pd.Timestamp("2025-10-26 00:00", tz="Europe/Rome")
    assert end == pd.Timestamp("2025-10-27 00:00", tz="Europe/Rome")


def test_add_resolution_detects_switch_to_15_minutes() -> None:
    hourly = pd.date_range("2025-09-30 00:00", "2025-09-30 23:00", freq="1h", tz="Europe/Rome")
    quarter = pd.date_range("2025-10-01 00:00", "2025-10-01 23:45", freq="15min", tz="Europe/Rome")
    ts = hourly.append(quarter).tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "area": "IT_NORD", "value": 1.0})

    out = add_resolution(df, ["area"])

    local_day = out["timestamp"].dt.tz_convert("Europe/Rome").dt.date
    assert set(out.loc[local_day == date(2025, 9, 30), "resolution_minutes"]) == {60}
    assert set(out.loc[local_day == date(2025, 10, 1), "resolution_minutes"]) == {15}


def test_add_resolution_is_per_group() -> None:
    ts60 = pd.date_range("2025-06-01", periods=24, freq="1h", tz="UTC")
    ts15 = pd.date_range("2025-06-01", periods=96, freq="15min", tz="UTC")
    df = pd.concat([
        pd.DataFrame({"timestamp": ts60, "area": "A", "value": 1.0}),
        pd.DataFrame({"timestamp": ts15, "area": "B", "value": 1.0}),
    ])
    out = add_resolution(df, ["area"])
    assert out.groupby("area")["resolution_minutes"].max().to_dict() == {"A": 60, "B": 15}
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_timeutils.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'italy_power.timeutils'`.

- [ ] **Step 3: Implement** — `src/italy_power/timeutils.py`

```python
"""Time helpers: local calendar days (DST-aware) and interval resolution."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from italy_power.config import LOCAL_TZ


def local_day_bounds(day: date, tz: str = LOCAL_TZ) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Local midnight of `day` and of the next day. Uses tz_localize, so DST days are exact."""
    start = pd.Timestamp(day.isoformat()).tz_localize(tz)
    end = pd.Timestamp((day + timedelta(days=1)).isoformat()).tz_localize(tz)
    return start, end


def hours_in_local_day(day: date, tz: str = LOCAL_TZ) -> float:
    start, end = local_day_bounds(day, tz)
    return (end - start) / pd.Timedelta(hours=1)


def add_resolution(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame:
    """Add `resolution_minutes`: the most frequent spacing per group and local day."""
    out = df.sort_values([*group_cols, "timestamp"]).reset_index(drop=True)
    day = out["timestamp"].dt.tz_convert(LOCAL_TZ).dt.date
    spacing = out.groupby(group_cols)["timestamp"].diff().dt.total_seconds().div(60)
    frame = out[group_cols].assign(day=day, spacing=spacing).dropna(subset=["spacing"])
    modes = (
        frame.groupby([*group_cols, "day", "spacing"]).size().rename("n").reset_index()
        .sort_values("n").drop_duplicates([*group_cols, "day"], keep="last")
        .drop(columns="n").rename(columns={"spacing": "resolution_minutes"})
    )
    out = out.assign(day=day).merge(modes, on=[*group_cols, "day"], how="left")
    out["resolution_minutes"] = out["resolution_minutes"].fillna(60).astype(int)
    return out.drop(columns="day")
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_timeutils.py -q`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/timeutils.py tests/test_timeutils.py
git commit -m "feat: add DST-aware day bounds and resolution inference"
```

---

### Task 4: Storage and HTTP helpers

**Files:**
- Create: `src/italy_power/storage.py`, `src/italy_power/http.py`, `tests/test_storage.py`, `tests/test_http.py`

**Interfaces:**
- Consumes: `paths.raw_dir()`
- Produces:
  - `storage.month_starts(start: date, end: date) -> list[date]`
  - `storage.raw_path(source: str, dataset: str, area: str, month: date) -> Path` → `raw/<source>/<dataset>/<area>/<YYYY-MM>.parquet`
  - `storage.needs_fetch(path: Path, month: date, today: date, refresh: bool = False) -> bool`
  - `storage.write_parquet(df: pd.DataFrame, path: Path) -> None` (atomic)
  - `storage.read_raw(source: str, dataset: str, area: str) -> pd.DataFrame` (empty DataFrame if none)
  - `storage.log_fetch(entry: dict[str, object]) -> None` → appends JSON line to `raw/fetch_log.jsonl`
  - `http.make_session() -> requests.Session`, `http.download(url: str, session: requests.Session | None = None, timeout: float = 60) -> bytes`
  - `http.is_transient(exc: BaseException) -> bool`
  - `http.with_retries(fn: Callable[[], T], attempts: int = 5, base_delay: float = 2.0, is_retryable: Callable[[BaseException], bool] = is_transient, sleep: Callable[[float], None] = time.sleep) -> T`

- [ ] **Step 1: Write the failing tests**

`tests/test_storage.py`:
```python
import json
from datetime import date

import pandas as pd

from italy_power import paths, storage


def test_month_starts_inclusive_across_years() -> None:
    assert storage.month_starts(date(2024, 11, 15), date(2025, 2, 1)) == [
        date(2024, 11, 1), date(2024, 12, 1), date(2025, 1, 1), date(2025, 2, 1),
    ]


def test_raw_path_layout() -> None:
    p = storage.raw_path("entsoe", "load", "IT_NORD", date(2025, 3, 1))
    assert p == paths.raw_dir() / "entsoe" / "load" / "IT_NORD" / "2025-03.parquet"


def test_needs_fetch_rules(tmp_path) -> None:
    existing = tmp_path / "x.parquet"
    existing.write_bytes(b"x")
    today = date(2026, 11, 28)
    assert storage.needs_fetch(tmp_path / "missing.parquet", date(2024, 1, 1), today)
    assert not storage.needs_fetch(existing, date(2024, 1, 1), today)
    assert storage.needs_fetch(existing, date(2024, 1, 1), today, refresh=True)
    assert storage.needs_fetch(existing, date(2026, 11, 1), today)  # current month
    assert storage.needs_fetch(existing, date(2026, 10, 1), today)  # previous month (revisions)


def test_write_and_read_raw_roundtrip() -> None:
    ts = pd.date_range("2025-01-01", periods=3, freq="1h", tz="UTC")
    for month in (date(2025, 1, 1), date(2025, 2, 1)):
        df = pd.DataFrame({"timestamp": ts, "value": [1.0, 2.0, 3.0], "area": "IT_SUD"})
        storage.write_parquet(df, storage.raw_path("entsoe", "load", "IT_SUD", month))
    out = storage.read_raw("entsoe", "load", "IT_SUD")
    assert len(out) == 6
    assert str(out["timestamp"].dt.tz) == "UTC"
    assert storage.read_raw("entsoe", "load", "NOPE").empty


def test_log_fetch_appends_json_lines() -> None:
    storage.log_fetch({"source": "entsoe", "status": "ok"})
    storage.log_fetch({"source": "ecb", "status": "no_data"})
    lines = (paths.raw_dir() / "fetch_log.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["source"] for line in lines] == ["entsoe", "ecb"]
    assert "logged_at" in json.loads(lines[0])
```

`tests/test_http.py`:
```python
import pytest
import requests

from italy_power.http import is_transient, with_retries


def _http_error(status: int) -> requests.HTTPError:
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


def test_is_transient() -> None:
    assert is_transient(requests.ConnectionError())
    assert is_transient(_http_error(429))
    assert is_transient(_http_error(503))
    assert not is_transient(_http_error(400))
    assert not is_transient(ValueError())


def test_with_retries_retries_transient_then_succeeds() -> None:
    calls, waits = [], []

    def flaky() -> str:
        calls.append(1)
        if len(calls) < 3:
            raise requests.ConnectionError()
        return "ok"

    assert with_retries(flaky, base_delay=1.0, sleep=waits.append) == "ok"
    assert waits == [1.0, 2.0]


def test_with_retries_does_not_retry_permanent_errors() -> None:
    def bad() -> None:
        raise _http_error(400)

    with pytest.raises(requests.HTTPError):
        with_retries(bad, sleep=lambda _: None)


def test_with_retries_gives_up_after_attempts() -> None:
    def always_down() -> None:
        raise requests.ConnectionError()

    with pytest.raises(requests.ConnectionError):
        with_retries(always_down, attempts=3, sleep=lambda _: None)
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_storage.py tests/test_http.py -q`
Expected: FAIL — modules not found.

- [ ] **Step 3: Implement** — `src/italy_power/storage.py`

```python
"""Raw data layout, monthly chunking, resume logic and Parquet IO."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from italy_power import paths


def month_starts(start: date, end: date) -> list[date]:
    """First day of every month from `start`'s month to `end`'s month, inclusive."""
    months: list[date] = []
    current = date(start.year, start.month, 1)
    while current <= end:
        months.append(current)
        current = date(current.year + current.month // 12, current.month % 12 + 1, 1)
    return months


def raw_path(source: str, dataset: str, area: str, month: date) -> Path:
    return paths.raw_dir() / source / dataset / area / f"{month:%Y-%m}.parquet"


def needs_fetch(path: Path, month: date, today: date, refresh: bool = False) -> bool:
    """Fetch when missing, when asked, or for the current and previous month (still revised)."""
    if refresh or not path.exists():
        return True
    months_ago = (today.year - month.year) * 12 + (today.month - month.month)
    return months_ago <= 1


def write_parquet(df: pd.DataFrame, path: Path) -> None:
    """Write atomically: a crash never leaves a half-written file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)


def read_raw(source: str, dataset: str, area: str) -> pd.DataFrame:
    files = sorted((paths.raw_dir() / source / dataset / area).glob("*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def log_fetch(entry: dict[str, object]) -> None:
    log = paths.raw_dir() / "fetch_log.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    record = {"logged_at": datetime.now(UTC).isoformat(timespec="seconds"), **entry}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, default=str) + "\n")
```

`src/italy_power/http.py`:
```python
"""HTTP session with retries, and a generic retry helper for client libraries."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "italy-power/0.1 (personal research project)"
TRANSIENT_STATUS = frozenset({429, 500, 502, 503, 504})
T = TypeVar("T")


def make_session() -> requests.Session:
    retry = Retry(
        total=5, backoff_factor=1.0, status_forcelist=sorted(TRANSIENT_STATUS),
        allowed_methods=("GET",),
    )
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def download(url: str, session: requests.Session | None = None, timeout: float = 60) -> bytes:
    response = (session or make_session()).get(url, timeout=timeout)
    response.raise_for_status()
    return response.content


def is_transient(exc: BaseException) -> bool:
    if isinstance(exc, requests.ConnectionError | requests.Timeout):
        return True
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return exc.response.status_code in TRANSIENT_STATUS
    return False


def with_retries(
    fn: Callable[[], T],
    attempts: int = 5,
    base_delay: float = 2.0,
    is_retryable: Callable[[BaseException], bool] = is_transient,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call `fn`, retrying transient failures with exponential backoff."""
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:
            if attempt == attempts or not is_retryable(exc):
                raise
            sleep(base_delay * 2 ** (attempt - 1))
    raise AssertionError("unreachable")
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_storage.py tests/test_http.py -q`
Expected: `9 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/storage.py src/italy_power/http.py tests/test_storage.py tests/test_http.py
git commit -m "feat: add raw storage layout and HTTP retry helpers"
```

---

### Task 5: ENTSO-E connector

**Files:**
- Create: `src/italy_power/sources/__init__.py` (empty docstring module), `src/italy_power/sources/entsoe.py`, `tests/sources/__init__.py` (empty), `tests/sources/test_entsoe.py`

**Interfaces:**
- Consumes: `config.ENTSOE_DATASETS`, `config.LOCAL_TZ`, `config.START_DATE`, `storage.*`, `http.with_retries`
- Produces:
  - raw schemas: prices/load → columns `timestamp` (UTC), `value` (float), `area` (str); generation → `timestamp`, `psr_type`, `direction` (`"generation"`|`"consumption"`), `value`, `area`
  - `entsoe.SOURCE = "entsoe"`
  - `entsoe.month_bounds(month: date) -> tuple[pd.Timestamp, pd.Timestamp]`
  - `entsoe.fetch_month(client: EntsoeClientLike, dataset: str, area: str, month: date) -> pd.DataFrame | None` (None = no data published)
  - `entsoe.FetchSummary` dataclass: `fetched: int, skipped: int, no_data: int, failed: list[str]`
  - `entsoe.fetch_all(client: EntsoeClientLike, today: date, refresh: bool = False, datasets: tuple[EntsoeDataset, ...] = ENTSOE_DATASETS, start: date = START_DATE) -> FetchSummary`
  - `entsoe.make_client() -> EntsoePandasClient`

Facts verified against the live API on 2026-11-28 (entsoe-py 1.0.0): `query_day_ahead_prices` returns a Series that **includes the end timestamp** (must be dropped); prices switch from 60 to 15 minutes on 2025-10-01; `query_load` returns a DataFrame with column `"Actual Load"`; `query_generation` returns MultiIndex columns `(psr_type, "Actual Aggregated" | "Actual Consumption")`, including `"Energy storage"`.

- [ ] **Step 1: Write the failing test** — `tests/sources/test_entsoe.py`

```python
from datetime import date

import pandas as pd
import pytest
from entsoe.exceptions import NoMatchingDataError

from italy_power import config, storage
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
        cols = pd.MultiIndex.from_tuples([
            ("Fossil Gas", "Actual Aggregated"),
            ("Energy storage", "Actual Aggregated"),
            ("Energy storage", "Actual Consumption"),
        ])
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


def test_fetch_all_records_failures_and_continues(monkeypatch) -> None:
    datasets = (config.EntsoeDataset("load", ("IT_SUD", "IT_SICI")),)

    class Broken(FakeClient):
        def query_load(self, country_code, start, end):
            if country_code == "IT_SUD":
                raise ValueError("boom")
            return super().query_load(country_code, start, end)

    summary = entsoe.fetch_all(Broken(), date(2024, 1, 20), datasets=datasets,
                               start=date(2024, 1, 1))
    assert summary.failed == ["load/IT_SUD/2024-01"]
    assert summary.fetched == 1


def test_make_client_requires_token(monkeypatch) -> None:
    monkeypatch.delenv("ENTSOE_API_KEY", raising=False)
    monkeypatch.setattr(entsoe, "load_dotenv", lambda: None)
    with pytest.raises(RuntimeError, match="ENTSOE_API_KEY"):
        entsoe.make_client()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/sources/test_entsoe.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement** — `src/italy_power/sources/entsoe.py`

```python
"""ENTSO-E Transparency Platform connector: day-ahead prices, load and generation."""

from __future__ import annotations

import os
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
    return pd.DataFrame({
        "timestamp": s.index.tz_convert("UTC"),
        "value": s.to_numpy(dtype=float),
        "area": area,
    })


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
    long = wide.stack(["psr_type", "direction"], future_stack=True).rename("value").reset_index()
    long["area"] = area
    return long.dropna(subset=["value"])[["timestamp", "psr_type", "direction", "value", "area"]]


_Query = Callable[[EntsoeClientLike, str, pd.Timestamp, pd.Timestamp], pd.DataFrame]

_QUERIES: dict[str, _Query] = {
    "day_ahead_prices": lambda c, a, s, e: _series_frame(
        c.query_day_ahead_prices(a, start=s, end=e), a, s, e
    ),
    "load": lambda c, a, s, e: _series_frame(c.query_load(a, start=s, end=e)["Actual Load"], a, s, e),
    "generation": lambda c, a, s, e: _generation_frame(c.query_generation(a, start=s, end=e), a, s, e),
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
                entry: dict[str, object] = {"source": SOURCE, "dataset": ds.name, "area": area,
                                            "month": f"{month:%Y-%m}"}
                try:
                    df = fetch_month(client, ds.name, area, month)
                except Exception as exc:
                    summary.failed.append(key)
                    storage.log_fetch({**entry, "status": "error", "detail": repr(exc)})
                    continue
                if df is None or df.empty:
                    summary.no_data += 1
                    storage.log_fetch({**entry, "status": "no_data"})
                    continue
                storage.write_parquet(df, path)
                summary.fetched += 1
                storage.log_fetch({**entry, "status": "ok", "rows": len(df)})
    return summary
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/sources/test_entsoe.py -q`
Expected: `7 passed`. Note: `with_retries` does not retry `ValueError`, so the failure test runs instantly.

- [ ] **Step 5: Live smoke check (manual, not a test)**

Run: `uv run python -c "from datetime import date; from italy_power.sources import entsoe; df = entsoe.fetch_month(entsoe.make_client(), 'generation', 'IT_SICI', date(2026, 10, 1)); print(df.groupby(['psr_type','direction']).size())"`
Expected: a list of production types for Sicily including `Energy storage` rows. Nothing is written to disk.

- [ ] **Step 6: Commit**

```bash
git add src/italy_power/sources tests/sources
git commit -m "feat: add ENTSO-E connector for prices, load and generation"
```

---

### Task 6: World Bank and ECB connectors

**Files:**
- Create: `src/italy_power/sources/worldbank.py`, `src/italy_power/sources/ecb.py`, `tests/sources/test_worldbank.py`, `tests/sources/test_ecb.py`

**Interfaces:**
- Consumes: `config.WORLD_BANK_CMO_MONTHLY_URL`, `config.ECB_USD_EUR_URL`, `config.START_DATE`, `http.download`, `storage.write_parquet`, `paths.raw_dir`
- Produces:
  - `worldbank.SERIES = "Natural gas, Europe"`
  - `worldbank.parse_monthly_prices(content: bytes, series: str = SERIES) -> pd.DataFrame` → columns `month` (Timestamp, first of month), `usd_per_mmbtu` (float)
  - `worldbank.fetch(session: requests.Session | None = None) -> pd.DataFrame` → writes `raw/worldbank/cmo_monthly.xlsx` and `raw/worldbank/natural_gas_europe.parquet`
  - `ecb.parse_rates(content: bytes) -> pd.DataFrame` → columns `date` (Timestamp), `usd_per_eur` (float)
  - `ecb.fetch(session: requests.Session | None = None) -> pd.DataFrame` → writes `raw/ecb/usd_eur.parquet`

Verified layout (2026-11-28): sheet `Monthly Prices`; row 4 holds series names (column 1 starts with "Crude oil"), row 5 units (`($/mmbtu)` for gas), data from row 6 with periods like `2026M10`. ECB CSV has columns `TIME_PERIOD` and `OBS_VALUE` (USD per 1 EUR).

- [ ] **Step 1: Write the failing tests**

`tests/sources/test_worldbank.py`:
```python
import io

import pandas as pd
import pytest

from italy_power.sources import worldbank


def _pink_sheet(unit: str = "($/mmbtu)") -> bytes:
    rows = [
        ["World Bank Commodity Price Data (The Pink Sheet)", None, None],
        ["monthly prices in nominal US dollars, 1960 to present", None, None],
        ["(monthly series are available only in nominal US dollars)", None, None],
        ["Updated on November 03, 2026", None, None],
        [None, "Crude oil, average", "Natural gas, Europe"],
        [None, "($/bbl)", unit],
        ["2024M01", 78.9, 9.84],
        ["2024M02", 80.1, "…"],
        ["2026M10", 65.0, 31.2],
    ]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame([["x"]]).to_excel(writer, sheet_name="Mismatch Details", header=False, index=False)
        pd.DataFrame(rows).to_excel(writer, sheet_name="Monthly Prices", header=False, index=False)
    return buf.getvalue()


def test_parse_monthly_prices() -> None:
    df = worldbank.parse_monthly_prices(_pink_sheet())
    assert list(df.columns) == ["month", "usd_per_mmbtu"]
    assert df["month"].tolist() == [pd.Timestamp("2024-01-01"), pd.Timestamp("2026-10-01")]
    assert df["usd_per_mmbtu"].tolist() == [9.84, 31.2]  # "…" (missing) is dropped


def test_parse_rejects_unexpected_unit() -> None:
    with pytest.raises(ValueError, match="unit"):
        worldbank.parse_monthly_prices(_pink_sheet(unit="($/kg)"))
```

`tests/sources/test_ecb.py`:
```python
import pandas as pd

from italy_power.sources import ecb

CSV = (
    "KEY,FREQ,CURRENCY,TIME_PERIOD,OBS_VALUE,OBS_STATUS\n"
    "EXR.D.USD.EUR.SP00.A,D,USD,2026-11-26,1.0975,A\n"
    "EXR.D.USD.EUR.SP00.A,D,USD,2026-11-27,1.0957,A\n"
)


def test_parse_rates() -> None:
    df = ecb.parse_rates(CSV.encode())
    assert list(df.columns) == ["date", "usd_per_eur"]
    assert df["date"].tolist() == [pd.Timestamp("2026-11-26"), pd.Timestamp("2026-11-27")]
    assert df["usd_per_eur"].tolist() == [1.0975, 1.0957]
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/sources/test_worldbank.py tests/sources/test_ecb.py -q`
Expected: FAIL — modules not found.

- [ ] **Step 3: Implement** — `src/italy_power/sources/worldbank.py`

```python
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
```

`src/italy_power/sources/ecb.py`:
```python
"""ECB euro foreign exchange reference rate: USD per EUR, daily."""

from __future__ import annotations

import io

import pandas as pd
import requests

from italy_power import config, paths, storage
from italy_power.http import download


def parse_rates(content: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(content), usecols=["TIME_PERIOD", "OBS_VALUE"])
    out = pd.DataFrame({
        "date": pd.to_datetime(df["TIME_PERIOD"]),
        "usd_per_eur": pd.to_numeric(df["OBS_VALUE"], errors="coerce"),
    })
    return out.dropna().reset_index(drop=True)


def fetch(session: requests.Session | None = None) -> pd.DataFrame:
    url = config.ECB_USD_EUR_URL.format(start=f"{config.START_DATE.year - 1}-12-01")
    df = parse_rates(download(url, session))
    storage.write_parquet(df, paths.raw_dir() / "ecb" / "usd_eur.parquet")
    return df
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/sources/test_worldbank.py tests/sources/test_ecb.py -q`
Expected: `3 passed`.

- [ ] **Step 5: Live smoke check (manual)**

Run: `uv run python -c "from italy_power.sources import worldbank, ecb; print(worldbank.fetch().tail(3)); print(ecb.fetch().tail(3))"`
Expected: the last World Bank months (to 2026-10) and the latest ECB rates. If the World Bank download is HTML instead of XLSX, the document id in the URL changed: open https://www.worldbank.org/en/research/commodity-markets, copy the current "Monthly prices" XLSX link into `config.WORLD_BANK_CMO_MONTHLY_URL`, and note it in `CHANGELOG.md`.

- [ ] **Step 6: Commit**

```bash
git add src/italy_power/sources/worldbank.py src/italy_power/sources/ecb.py tests/sources/test_worldbank.py tests/sources/test_ecb.py
git commit -m "feat: add World Bank gas and ECB exchange rate connectors"
```

---

### Task 7: EEX connectors (EUA auctions and NGP TTF history)

**Files:**
- Create: `src/italy_power/sources/eex_auctions.py`, `src/italy_power/sources/eex_ngp.py`, `tests/sources/test_eex_auctions.py`, `tests/sources/test_eex_ngp.py`

**Interfaces:**
- Consumes: `config.EEX_*` URLs, `config.START_DATE`, `http.download`, `storage.write_parquet`, `paths.raw_dir`
- Produces:
  - `eex_auctions.parse_auction_report(content: bytes) -> pd.DataFrame` → columns `date` (Timestamp), `auction` (str), `price_eur_t` (float); only successful auctions
  - `eex_auctions.fetch(today: date, refresh: bool = False, session=None) -> pd.DataFrame` → writes `raw/eex_auctions/auctions.parquet` (deduplicated on `date`, `auction`)
  - `eex_ngp.parse_ngp_csv(content: bytes) -> pd.DataFrame` → columns `date` (Timestamp), `ttf_eur_mwh`, `volume_mwh`, `trades`
  - `eex_ngp.merge_history(history: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame` (newest download wins per date, sorted)
  - `eex_ngp.fetch(today: date, session=None) -> pd.DataFrame` → archives the CSV as `raw/eex_ngp/downloads/<today>.csv`, updates `raw/eex_ngp/ttf_ngp_history.parquet`

Verified layout (2026-11-28): auction XLSX has one sheet; the header row contains `Date, Time, Auction Name, Contract, Status, Auction Price €/tCO2, …` (row 5); one auction per business day. NGP CSV: UTF-8 with BOM, `;` separator, trailing `;`, columns `Index name;Delivery date;Index Value (€/MWh);Index Volume (MWh);Number of trades`.

- [ ] **Step 1: Inspect the archive ZIP (discovery, one minute)**

Run: `uv run python -c "import io, zipfile; from italy_power import config; from italy_power.http import download; z = zipfile.ZipFile(io.BytesIO(download(config.EEX_AUCTIONS_ARCHIVE_URL))); print(z.namelist())"`
Expected: a list of yearly files. Record the names of the 2023, 2024 and 2025 files. If they are `.xlsx` with the same header as the 2026 file, the parser below applies unchanged; if a year uses a different header (e.g. no `Status` column), the parser already tolerates that. If the archive URL returns 404, open https://www.eex.com/en/market-data/market-data-hub/environmentals-data, copy the current archive link into `config.EEX_AUCTIONS_ARCHIVE_URL`.

- [ ] **Step 2: Write the failing tests**

`tests/sources/test_eex_auctions.py`:
```python
import io

import pandas as pd

from italy_power.sources import eex_auctions


def _report(with_status: bool = True) -> bytes:
    header = ["Date", "Time", "Auction Name", "Contract", "Status", "Auction Price €/tCO2"]
    rows = [
        [None] * 6,
        [None, None, None, "Public", None, None],
        [None, "More information", None, None, None, None],
        [None] * 6,
        [None, None, None, None, None, "Prices"],
        header,
        ["2026-11-27", "11:00", "Auction 4. Period DE", "T3PA", "successful", 84.31],
        ["2026-11-26", "11:00", "Auction 4. Period CAP3 EU", "T3PA", "successful", 83.15],
        ["2026-11-25", "11:00", "Auction 4. Period CAP3 EU", "T3PA", "cancelled", None],
    ]
    if not with_status:
        rows = [[c for i, c in enumerate(r) if i != 4] for r in rows]
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, header=False, index=False)
    return buf.getvalue()


def test_parse_keeps_successful_auctions() -> None:
    df = eex_auctions.parse_auction_report(_report())
    assert list(df.columns) == ["date", "auction", "price_eur_t"]
    assert df["price_eur_t"].tolist() == [84.31, 83.15]
    assert df["date"].tolist() == [pd.Timestamp("2026-11-27"), pd.Timestamp("2026-11-26")]


def test_parse_tolerates_missing_status_column() -> None:
    df = eex_auctions.parse_auction_report(_report(with_status=False))
    assert df["price_eur_t"].tolist() == [84.31, 83.15]
```

`tests/sources/test_eex_ngp.py`:
```python
import pandas as pd

from italy_power.sources import eex_ngp

CSV = (
    "\ufeffIndex name;Delivery date;Index Value (€/MWh);Index Volume (MWh);Number of trades;\n"
    "TTF Neutral Gas Price 2026-11-26;2026-11-26;88.618;4446082;3937\n"
    "TTF Neutral Gas Price 2026-11-25;2026-11-25;91.62;3944900;3546\n"
)


def test_parse_ngp_csv() -> None:
    df = eex_ngp.parse_ngp_csv(CSV.encode("utf-8"))
    assert list(df.columns) == ["date", "ttf_eur_mwh", "volume_mwh", "trades"]
    assert df["date"].tolist() == [pd.Timestamp("2026-11-26"), pd.Timestamp("2026-11-25")]
    assert df["ttf_eur_mwh"].tolist() == [88.618, 91.62]


def test_merge_history_newest_wins_and_sorted() -> None:
    old = pd.DataFrame({"date": pd.to_datetime(["2026-11-24", "2026-11-25"]),
                        "ttf_eur_mwh": [90.0, 91.0], "volume_mwh": [1, 1], "trades": [1, 1]})
    new = pd.DataFrame({"date": pd.to_datetime(["2026-11-25", "2026-11-26"]),
                        "ttf_eur_mwh": [91.62, 88.618], "volume_mwh": [2, 2], "trades": [2, 2]})
    out = eex_ngp.merge_history(old, new)
    assert out["date"].tolist() == list(pd.to_datetime(["2026-11-24", "2026-11-25", "2026-11-26"]))
    assert out["ttf_eur_mwh"].tolist() == [90.0, 91.62, 88.618]


def test_merge_history_from_empty() -> None:
    new = eex_ngp.parse_ngp_csv(CSV.encode("utf-8"))
    assert len(eex_ngp.merge_history(pd.DataFrame(), new)) == 2
```

- [ ] **Step 3: Run to verify failure**

Run: `uv run pytest tests/sources/test_eex_auctions.py tests/sources/test_eex_ngp.py -q`
Expected: FAIL — modules not found.

- [ ] **Step 4: Implement** — `src/italy_power/sources/eex_auctions.py`

```python
"""EEX EU ETS primary auction results: clearing price per auction (EUR/tCO2).

Restricted source: raw values are stored locally only and never committed or shown.
"""

from __future__ import annotations

import io
import zipfile
from datetime import date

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
    out = pd.DataFrame({
        "date": pd.to_datetime(df["Date"]),
        "auction": df["Auction Name"].astype(str),
        "price_eur_t": pd.to_numeric(df[price_col], errors="coerce"),
    })
    return out.dropna(subset=["date", "price_eur_t"]).reset_index(drop=True)


def _archive_reports(content: bytes, years: set[int]) -> list[pd.DataFrame]:
    frames = []
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        for name in z.namelist():
            if name.lower().endswith(".xlsx") and any(str(y) in name for y in years):
                frames.append(parse_auction_report(z.read(name)))
    return frames


def fetch(today: date, refresh: bool = False, session: requests.Session | None = None) -> pd.DataFrame:
    folder = paths.raw_dir() / FOLDER
    archive_cache = folder / "archive_2012_2025.parquet"
    first_year = config.START_DATE.year - 1  # December of the previous year seeds carry-forward
    if refresh or not archive_cache.exists():
        frames = _archive_reports(download(config.EEX_AUCTIONS_ARCHIVE_URL, session),
                                  set(range(first_year, 2026)))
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
```

`src/italy_power/sources/eex_ngp.py`:
```python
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
    return pd.DataFrame({
        "date": pd.to_datetime(df["Delivery date"]),
        "ttf_eur_mwh": pd.to_numeric(df[value_col], errors="coerce"),
        "volume_mwh": pd.to_numeric(df[volume_col], errors="coerce"),
        "trades": pd.to_numeric(df["Number of trades"], errors="coerce"),
    }).dropna(subset=["ttf_eur_mwh"])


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
```

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/sources/test_eex_auctions.py tests/sources/test_eex_ngp.py -q`
Expected: `5 passed`.

- [ ] **Step 6: Live smoke check (manual)**

Run: `uv run python -c "from datetime import date; from italy_power.sources import eex_auctions, eex_ngp; a = eex_auctions.fetch(date.today()); print(a['date'].min(), a['date'].max(), len(a)); n = eex_ngp.fetch(date.today()); print(n['date'].min(), n['date'].max(), len(n))"`
Expected: auctions from about 2023-12 to the latest auction day; NGP history of about 60 days ending yesterday.

- [ ] **Step 7: Commit**

```bash
git add src/italy_power/sources/eex_auctions.py src/italy_power/sources/eex_ngp.py tests/sources/test_eex_auctions.py tests/sources/test_eex_ngp.py
git commit -m "feat: add EEX auction and NGP TTF connectors with history"
```

---

### Task 8: ICE Endex access check (spike) and decision record

**Files:**
- Create: `docs/adr/0004-ice-endex-ttf.md`
- Modify (only if ICE is dropped): `docs/design/2026-11-27-design.md` (source table and §10 item 4)

**Interfaces:**
- Produces: a recorded decision. No code in this plan: if free history is confirmed, a connector `sources/ice.py` becomes its own task in Plan 2 (with the parser written against a real downloaded sample).

- [ ] **Step 1: Check public access (timebox 30 minutes)**

Try, without logging in and without any credentials:
1. The TTF futures product page https://www.ice.com/products/27996665/Dutch-TTF-Natural-Gas-Futures — look for a "Data"/"Settlement prices" download.
2. ICE end-of-day reports listing https://www.ice.com/marketdata/reports (look for an ICE Endex TTF settlement report and whether historical dates can be selected).
Record for each: URL, whether a file downloads without login, format, how far back history goes, and the terms shown.

- [ ] **Step 2: Write the decision record** — `docs/adr/0004-ice-endex-ttf.md`

Use this template, filling in the findings from Step 1:
```markdown
# ADR 0004 — ICE Endex TTF settlements

- Status: Accepted
- Date: <date of the check>

## Context
Daily TTF prices are needed for the gas power cost. EEX NGP is free for 60 days only; the
World Bank series is monthly. ICE Endex is the primary TTF exchange; its market data policy
restricts redistribution without consent.

## Findings
<URLs checked, what downloads without login, history depth, terms>

## Decision
<Either: "ICE is not used: no free history is available without an account." Or: "ICE
end-of-day TTF settlements are used for days not covered by EEX NGP, for derived values only,
never displayed or exported; connector added in Plan 2.">

## Consequences
<Effect on the gas price priority in the methodology.>
```

- [ ] **Step 3: If ICE is dropped, update the spec**

In `docs/design/2026-11-27-design.md`: change the ICE row's Access column to `Not used — see ADR 0004`; in M2 remove priority (2); in §10 replace item 4 with `ICE Endex: checked, see ADR 0004.`

- [ ] **Step 4: Commit**

```bash
git add docs/adr/0004-ice-endex-ttf.md docs/design/2026-11-27-design.md
git commit -m "docs: record ICE Endex access decision"
```

---

### Task 9: Validation checks

**Files:**
- Create: `src/italy_power/validation/__init__.py`, `src/italy_power/validation/checks.py`, `tests/validation/__init__.py`, `tests/validation/test_checks.py`

**Interfaces:**
- Consumes: `config` thresholds, `timeutils.add_resolution`, `timeutils.hours_in_local_day`
- Produces (every check returns `list[CheckResult]`):
  - `CheckResult` frozen dataclass: `check: str, dataset: str, area: str, status: Literal["pass","warn","fail"], detail: str`
  - `check_duplicates(df, dataset, area, keys: list[str])`
  - `check_coverage(df, dataset, area, start: date, end: date)` — warn if data starts after `start` or ends more than 2 days before `end`
  - `check_completeness(df, dataset, area, group_cols: list[str] | None = None)` — missing intervals per local day vs expected (DST-aware); pass if none, warn if share ≤ `MISSING_FAIL_SHARE`, else fail; detail lists worst days
  - `check_resolution(df, dataset, area)` — always pass; detail states resolutions seen and the switch date(s)
  - `check_range(df, dataset, area, low: float, high: float, column: str = "value")` — fail if any value outside
  - `check_zonal_load_sum(zonal: pd.DataFrame, national: pd.DataFrame)` — median relative gap of hourly sums; warn above `ZONAL_LOAD_TOLERANCE`
  - `check_gas_cross_source(daily: pd.DataFrame, monthly_eur: pd.DataFrame, source_name: str)` — inputs: `daily` columns `date, ttf_eur_mwh`; `monthly_eur` columns `month, eur_mwh`; for months covered by ≥ 15 days of daily data, warn if relative gap > `GAS_CROSS_CHECK_TOLERANCE`

- [ ] **Step 1: Write the failing tests** — `tests/validation/test_checks.py`

```python
from datetime import date

import pandas as pd

from italy_power.validation import checks


def _hourly(start: str, end: str, area: str = "IT_NORD", value: float = 50.0) -> pd.DataFrame:
    ts = pd.date_range(start, end, freq="1h", tz="Europe/Rome", inclusive="left").tz_convert("UTC")
    return pd.DataFrame({"timestamp": ts, "value": value, "area": area})


def test_duplicates_fail() -> None:
    df = _hourly("2025-06-01", "2025-06-02")
    dup = pd.concat([df, df.iloc[:2]])
    assert checks.check_duplicates(df, "prices", "IT_NORD", ["timestamp"])[0].status == "pass"
    res = checks.check_duplicates(dup, "prices", "IT_NORD", ["timestamp"])[0]
    assert res.status == "fail"
    assert "2" in res.detail


def test_completeness_handles_dst_days() -> None:
    # 2025-03-30 has 23 hours and 2025-10-26 has 25: complete data must pass.
    df = pd.concat([_hourly("2025-03-30", "2025-03-31"), _hourly("2025-10-26", "2025-10-27")])
    assert checks.check_completeness(df, "prices", "IT_NORD")[0].status == "pass"


def test_completeness_warns_on_small_gap_and_fails_on_large() -> None:
    df = _hourly("2025-01-01", "2025-05-01")  # 2879 hours
    small = df.drop(index=df.index[100:110])  # 10 missing < 1 %
    large = df.drop(index=df.index[100:200])  # 100 missing > 1 %, incl. three whole days
    assert checks.check_completeness(small, "prices", "IT_NORD")[0].status == "warn"
    assert checks.check_completeness(large, "prices", "IT_NORD")[0].status == "fail"


def test_completeness_after_switch_to_15_minutes() -> None:
    ts = pd.date_range("2025-10-01", "2025-10-03", freq="15min", tz="Europe/Rome",
                       inclusive="left").tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "value": 1.0, "area": "IT_NORD"})
    assert checks.check_completeness(df, "prices", "IT_NORD")[0].status == "pass"


def test_completeness_per_group_for_generation() -> None:
    base = _hourly("2025-06-01", "2025-06-03")
    gen = pd.concat([
        base.assign(psr_type="Solar", direction="generation"),
        base.iloc[:-5].assign(psr_type="Fossil Gas", direction="generation"),
    ])
    res = checks.check_completeness(gen, "generation", "IT", ["psr_type", "direction"])[0]
    assert res.status == "fail"  # 5 of 96 rows missing > 1 %
    assert "Fossil Gas" in res.detail


def test_resolution_reports_switch_date() -> None:
    df = pd.concat([
        _hourly("2025-09-30", "2025-10-01"),
        pd.DataFrame({
            "timestamp": pd.date_range("2025-10-01", periods=96, freq="15min",
                                       tz="Europe/Rome").tz_convert("UTC"),
            "value": 1.0, "area": "IT_NORD",
        }),
    ])
    res = checks.check_resolution(df, "prices", "IT_NORD")[0]
    assert res.status == "pass"
    assert "2025-10-01" in res.detail


def test_range_fails_outside_bounds() -> None:
    df = _hourly("2025-06-01", "2025-06-02")
    df.loc[3, "value"] = 9999.0
    assert checks.check_range(df, "prices", "IT_NORD", -500, 5000)[0].status == "fail"


def test_coverage_warns_when_data_ends_early() -> None:
    df = _hourly("2024-01-01", "2024-02-01")
    res = checks.check_coverage(df, "prices", "IT_NORD", date(2024, 1, 1), date(2024, 3, 1))
    assert res[0].status == "warn"


def test_zonal_load_sum() -> None:
    zone_a, zone_b = _hourly("2025-06-01", "2025-06-02", "A", 600.0), _hourly("2025-06-01", "2025-06-02", "B", 400.0)
    zonal = pd.concat([zone_a, zone_b])
    good = _hourly("2025-06-01", "2025-06-02", "IT", 1010.0)
    bad = _hourly("2025-06-01", "2025-06-02", "IT", 1200.0)
    assert checks.check_zonal_load_sum(zonal, good)[0].status == "pass"
    assert checks.check_zonal_load_sum(zonal, bad)[0].status == "warn"


def test_gas_cross_source() -> None:
    days = pd.date_range("2026-10-01", "2026-10-31", freq="D")
    daily = pd.DataFrame({"date": days, "ttf_eur_mwh": 30.0})
    close = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "eur_mwh": [31.0]})
    far = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "eur_mwh": [40.0]})
    assert checks.check_gas_cross_source(daily, close, "eex_ngp")[0].status == "pass"
    assert checks.check_gas_cross_source(daily, far, "eex_ngp")[0].status == "warn"
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/validation/test_checks.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement** — `src/italy_power/validation/checks.py`

```python
"""Data quality checks. Each check returns CheckResult records; checks never modify data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

import pandas as pd

from italy_power import config
from italy_power.timeutils import add_resolution, hours_in_local_day

Status = Literal["pass", "warn", "fail"]


@dataclass(frozen=True)
class CheckResult:
    check: str
    dataset: str
    area: str
    status: Status
    detail: str


def check_duplicates(df: pd.DataFrame, dataset: str, area: str, keys: list[str]) -> list[CheckResult]:
    n = int(df.duplicated(keys).sum())
    status: Status = "fail" if n else "pass"
    return [CheckResult("duplicates", dataset, area, status, f"{n} duplicated rows on {keys}")]


def check_coverage(df: pd.DataFrame, dataset: str, area: str, start: date, end: date) -> list[CheckResult]:
    local = df["timestamp"].dt.tz_convert(config.LOCAL_TZ)
    first, last = local.min().date(), local.max().date()
    late_start = first > start
    early_end = (end - last).days > 2
    status: Status = "warn" if late_start or early_end else "pass"
    return [CheckResult("coverage", dataset, area, status,
                        f"data from {first} to {last}; expected {start} to {end}")]


def _missing_by_day(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame:
    with_res = add_resolution(df, group_cols) if group_cols else add_resolution(
        df.assign(_g=0), ["_g"]).drop(columns="_g")
    day = with_res["timestamp"].dt.tz_convert(config.LOCAL_TZ).dt.date
    keys = [*group_cols, "day"]
    per_day = (
        with_res.assign(day=day)
        .groupby(keys)
        .agg(actual=("timestamp", "size"), resolution=("resolution_minutes", "min"))
        .reset_index()
    )
    # Include days with no rows at all: otherwise a fully missing day would go unnoticed.
    calendar = pd.DataFrame(
        {"day": pd.date_range(per_day["day"].min(), per_day["day"].max(), freq="D").date}
    )
    grid = per_day[group_cols].drop_duplicates().merge(calendar, how="cross") if group_cols \
        else calendar
    per_day = grid.merge(per_day, on=keys, how="left")
    per_day["actual"] = per_day["actual"].fillna(0).astype(int)
    resolution = per_day.groupby(group_cols)["resolution"] if group_cols else per_day["resolution"]
    per_day["resolution"] = resolution.ffill().fillna(60)
    hours = per_day["day"].map(hours_in_local_day)
    per_day["expected"] = (hours * 60 / per_day["resolution"]).round().astype(int)
    per_day["missing"] = (per_day["expected"] - per_day["actual"]).clip(lower=0)
    return per_day


def check_completeness(
    df: pd.DataFrame, dataset: str, area: str, group_cols: list[str] | None = None
) -> list[CheckResult]:
    groups = group_cols or []
    per_day = _missing_by_day(df, groups)
    expected, missing = int(per_day["expected"].sum()), int(per_day["missing"].sum())
    share = missing / expected if expected else 1.0
    status: Status = "pass" if missing == 0 else (
        "warn" if share <= config.MISSING_FAIL_SHARE else "fail")
    worst = per_day.nlargest(3, "missing")
    worst = worst[worst["missing"] > 0]
    where = "; ".join(
        " ".join(str(r[c]) for c in [*groups, "day"]) + f": {r['missing']} missing"
        for _, r in worst.iterrows()
    )
    detail = f"{missing} of {expected} intervals missing ({share:.3%})" + (f"; worst: {where}" if where else "")
    return [CheckResult("completeness", dataset, area, status, detail)]


def check_resolution(df: pd.DataFrame, dataset: str, area: str) -> list[CheckResult]:
    with_res = add_resolution(df.assign(_g=0), ["_g"])
    day = with_res["timestamp"].dt.tz_convert(config.LOCAL_TZ).dt.date
    per_day = with_res.assign(day=day).groupby("day")["resolution_minutes"].min()
    changes = per_day[per_day.ne(per_day.shift())].iloc[1:]
    seen = sorted(set(per_day))
    switches = ", ".join(f"{d} -> {m} min" for d, m in changes.items()) or "none"
    return [CheckResult("resolution", dataset, area, "pass",
                        f"resolutions seen: {seen} minutes; switches: {switches}")]


def check_range(
    df: pd.DataFrame, dataset: str, area: str, low: float, high: float, column: str = "value"
) -> list[CheckResult]:
    bad = df[(df[column] < low) | (df[column] > high)]
    status: Status = "fail" if len(bad) else "pass"
    detail = f"{len(bad)} values outside [{low}, {high}]"
    if len(bad):
        detail += f"; e.g. {bad[column].iloc[0]} at {bad['timestamp'].iloc[0]}"
    return [CheckResult("range", dataset, area, status, detail)]


def _hourly_sum(df: pd.DataFrame) -> pd.Series:
    return df.assign(hour=df["timestamp"].dt.floor("h")).groupby(["hour", "area"])["value"].mean() \
        .groupby("hour").sum()


def check_zonal_load_sum(zonal: pd.DataFrame, national: pd.DataFrame) -> list[CheckResult]:
    zones, italy = _hourly_sum(zonal), _hourly_sum(national)
    joined = pd.concat({"zones": zones, "italy": italy}, axis=1).dropna()
    gap = ((joined["zones"] - joined["italy"]).abs() / joined["italy"]).median()
    status: Status = "warn" if gap > config.ZONAL_LOAD_TOLERANCE else "pass"
    return [CheckResult("zonal_load_sum", "load", "IT", status,
                        f"median relative gap between sum of zones and Italy: {gap:.2%} "
                        f"over {len(joined)} hours")]


def check_gas_cross_source(
    daily: pd.DataFrame, monthly_eur: pd.DataFrame, source_name: str
) -> list[CheckResult]:
    d = daily.assign(month=daily["date"].dt.to_period("M").dt.to_timestamp())
    stats = d.groupby("month")["ttf_eur_mwh"].agg(["mean", "size"])
    stats = stats[stats["size"] >= 15]
    joined = stats.join(monthly_eur.set_index("month")["eur_mwh"], how="inner")
    if joined.empty:
        return [CheckResult("gas_cross_source", "gas", source_name, "pass",
                            "no month with both sources yet")]
    joined["gap"] = (joined["mean"] - joined["eur_mwh"]).abs() / joined["eur_mwh"]
    worst = joined["gap"].max()
    status: Status = "warn" if worst > config.GAS_CROSS_CHECK_TOLERANCE else "pass"
    months = ", ".join(f"{m:%Y-%m}: {g:.1%}" for m, g in joined["gap"].items())
    return [CheckResult("gas_cross_source", "gas", source_name, status,
                        f"monthly gap vs World Bank: {months}")]
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/validation/test_checks.py -q`
Expected: `11 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/validation tests/validation
git commit -m "feat: add data quality checks"
```

---

### Task 10: Schemas, report and validation runner

**Files:**
- Create: `src/italy_power/validation/schemas.py`, `src/italy_power/validation/report.py`, `src/italy_power/validation/run.py`, `tests/validation/test_run.py`

**Interfaces:**
- Consumes: `checks.*`, `storage.read_raw`, `paths.*`, `config.*`, `transform.fuels.worldbank_monthly_eur` (Task 12 — to avoid a cycle, `run.py` imports it inside the function)
- Produces:
  - `schemas.SERIES_SCHEMA`, `schemas.GENERATION_SCHEMA` (pandera `DataFrameSchema`), `schemas.check_schema(df, schema, dataset, area) -> list[CheckResult]`
  - `report.write_report(results: list[CheckResult], path: Path) -> None` (JSON: `generated_at`, `summary` counts, `results`)
  - `report.read_report(path: Path) -> list[CheckResult]`
  - `report.failed_datasets(results: list[CheckResult]) -> set[str]`
  - `run.validate_electricity(today: date) -> list[CheckResult]`, `run.validate_fuels() -> list[CheckResult]`, `run.validate_all(today: date) -> list[CheckResult]` (also writes `reports/quality.json`)

- [ ] **Step 1: Write the failing test** — `tests/validation/test_run.py`

```python
import json
from datetime import date

import pandas as pd

from italy_power import paths, storage
from italy_power.validation import report, run
from italy_power.validation.checks import CheckResult


def _write_month(dataset: str, area: str, start: str, end: str, value: float = 50.0) -> None:
    ts = pd.date_range(start, end, freq="1h", tz="Europe/Rome", inclusive="left").tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "value": value, "area": area})
    storage.write_parquet(df, storage.raw_path("entsoe", dataset, area, date.fromisoformat(start)))


def test_report_roundtrip_and_failed_datasets(tmp_path) -> None:
    results = [
        CheckResult("range", "day_ahead_prices", "IT_NORD", "fail", "x"),
        CheckResult("coverage", "load", "IT", "warn", "y"),
    ]
    path = tmp_path / "quality.json"
    report.write_report(results, path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["summary"] == {"pass": 0, "warn": 1, "fail": 1}
    assert report.read_report(path) == results
    assert report.failed_datasets(results) == {"day_ahead_prices"}


def test_validate_electricity_runs_checks_on_raw_files() -> None:
    _write_month("day_ahead_prices", "IT_NORD", "2024-01-01", "2024-02-01")
    results = run.validate_electricity(today=date(2024, 1, 31))
    names = {(r.check, r.dataset, r.area) for r in results}
    assert ("completeness", "day_ahead_prices", "IT_NORD") in names
    assert ("schema", "day_ahead_prices", "IT_NORD") in names
    assert all(r.status != "fail" for r in results if r.area == "IT_NORD")


def test_missing_area_is_reported_as_warning() -> None:
    results = run.validate_electricity(today=date(2024, 1, 31))
    missing = [r for r in results if r.check == "presence" and r.area == "IT_SARD"]
    assert missing
    assert missing[0].status == "warn"


def test_validate_all_writes_quality_report() -> None:
    _write_month("day_ahead_prices", "IT_NORD", "2024-01-01", "2024-02-01")
    run.validate_all(today=date(2024, 1, 31))
    assert (paths.reports_dir() / "quality.json").exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/validation/test_run.py -q`
Expected: FAIL — modules not found.

- [ ] **Step 3: Implement**

`src/italy_power/validation/schemas.py`:
```python
"""Declared structure of raw tables (pandera)."""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

from italy_power.validation.checks import CheckResult

_TIMESTAMP = pa.Column(pd.DatetimeTZDtype(tz="UTC"), nullable=False)

SERIES_SCHEMA = pa.DataFrameSchema(
    {"timestamp": _TIMESTAMP, "value": pa.Column(float, nullable=False), "area": pa.Column(str)},
    strict=True,
)

GENERATION_SCHEMA = pa.DataFrameSchema(
    {
        "timestamp": _TIMESTAMP,
        "psr_type": pa.Column(str),
        "direction": pa.Column(str, pa.Check.isin(["generation", "consumption"])),
        "value": pa.Column(float, nullable=False),
        "area": pa.Column(str),
    },
    strict=True,
)


def check_schema(df: pd.DataFrame, schema: pa.DataFrameSchema, dataset: str, area: str) -> list[CheckResult]:
    try:
        schema.validate(df, lazy=True)
    except (pa.errors.SchemaErrors, pa.errors.SchemaError) as exc:
        return [CheckResult("schema", dataset, area, "fail", str(exc).splitlines()[0][:300])]
    return [CheckResult("schema", dataset, area, "pass", "matches declared schema")]
```
If `import pandera.pandas` fails on the installed pandera version, use `import pandera as pa` (older API) and re-run.

`src/italy_power/validation/report.py`:
```python
"""Quality report: JSON file written by the pipeline and read by the dashboard."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from italy_power.validation.checks import CheckResult


def write_report(results: list[CheckResult], path: Path) -> None:
    counts = Counter(r.status for r in results)
    payload = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "summary": {s: counts.get(s, 0) for s in ("pass", "warn", "fail")},
        "results": [asdict(r) for r in results],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def read_report(path: Path) -> list[CheckResult]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [CheckResult(**r) for r in payload["results"]]


def failed_datasets(results: list[CheckResult]) -> set[str]:
    return {r.dataset for r in results if r.status == "fail"}
```

`src/italy_power/validation/run.py`:
```python
"""Run every check over the raw data and write reports/quality.json."""

from __future__ import annotations

from datetime import date

import pandas as pd

from italy_power import config, paths, storage
from italy_power.validation import checks, report, schemas
from italy_power.validation.checks import CheckResult

_RANGES = {
    "day_ahead_prices": config.PRICE_RANGE,
    "load": config.LOAD_RANGE_MW,
    "generation": config.GENERATION_RANGE_MW,
}


def validate_electricity(today: date) -> list[CheckResult]:
    results: list[CheckResult] = []
    for ds in config.ENTSOE_DATASETS:
        is_gen = ds.name == "generation"
        keys = ["timestamp", "psr_type", "direction"] if is_gen else ["timestamp"]
        groups = ["psr_type", "direction"] if is_gen else None
        schema = schemas.GENERATION_SCHEMA if is_gen else schemas.SERIES_SCHEMA
        for area in ds.areas:
            df = storage.read_raw("entsoe", ds.name, area)
            if df.empty:
                results.append(CheckResult("presence", ds.name, area, "warn", "no raw data"))
                continue
            low, high = _RANGES[ds.name]
            results += schemas.check_schema(df, schema, ds.name, area)
            results += checks.check_duplicates(df, ds.name, area, keys)
            results += checks.check_coverage(df, ds.name, area, config.START_DATE, today)
            results += checks.check_completeness(df, ds.name, area, groups)
            results += checks.check_resolution(df, ds.name, area)
            results += checks.check_range(df, ds.name, area, low, high)
    zonal = pd.concat([storage.read_raw("entsoe", "load", z) for z in config.ITALIAN_ZONES])
    national = storage.read_raw("entsoe", "load", config.ITALY)
    if not zonal.empty and not national.empty:
        results += checks.check_zonal_load_sum(zonal, national)
    return results


def validate_fuels() -> list[CheckResult]:
    from italy_power.transform.fuels import worldbank_monthly_eur  # avoid import cycle

    raw = paths.raw_dir()
    ngp_path = raw / "eex_ngp" / "ttf_ngp_history.parquet"
    wb_path = raw / "worldbank" / "natural_gas_europe.parquet"
    fx_path = raw / "ecb" / "usd_eur.parquet"
    if not (ngp_path.exists() and wb_path.exists() and fx_path.exists()):
        return [CheckResult("presence", "gas", "all", "warn", "gas sources not all downloaded")]
    monthly = worldbank_monthly_eur(pd.read_parquet(wb_path), pd.read_parquet(fx_path))
    return checks.check_gas_cross_source(pd.read_parquet(ngp_path), monthly, "eex_ngp")


def validate_all(today: date) -> list[CheckResult]:
    results = validate_electricity(today) + validate_fuels()
    report.write_report(results, paths.reports_dir() / "quality.json")
    return results
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/validation -q`
Expected: all pass (`test_validate_all_writes_quality_report` needs Task 12's `transform.fuels`; until then it fails with `ModuleNotFoundError` — if executing tasks in order, temporarily mark it `@pytest.mark.skip(reason="needs Task 12")` and remove the mark in Task 12 Step 4).

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/validation tests/validation
git commit -m "feat: add schemas, quality report and validation runner"
```

---

### Task 11: Processed electricity tables

**Files:**
- Create: `src/italy_power/transform/__init__.py`, `src/italy_power/transform/tables.py`, `tests/transform/__init__.py`, `tests/transform/test_tables.py`

**Interfaces:**
- Consumes: `storage.read_raw`, `timeutils.add_resolution`, `paths.processed_dir`, `config.ENTSOE_DATASETS`
- Produces:
  - processed tables under `data/processed/<table>/<year>.parquet` (year = UTC year of the timestamp):
    - `prices`: `area, timestamp, resolution_minutes, price_eur_mwh`
    - `load`: `area, timestamp, resolution_minutes, load_mw`
    - `generation`: `area, timestamp, resolution_minutes, psr_type, direction, mw`
  - `tables.TABLES: dict[str, tuple[str, str]]` mapping dataset → (table name, value column)
  - `tables.build_table(dataset: str) -> pd.DataFrame`
  - `tables.write_partitioned(df: pd.DataFrame, table: str) -> list[Path]`
  - `tables.read_table(table: str) -> pd.DataFrame`
  - `tables.build_electricity(skip: set[str]) -> dict[str, int]` (rows written per table; datasets in `skip` are not rebuilt)

- [ ] **Step 1: Write the failing test** — `tests/transform/test_tables.py`

```python
from datetime import date

import pandas as pd

from italy_power import paths, storage
from italy_power.transform import tables


def _raw(dataset: str, area: str, start: str, periods: int, freq: str) -> None:
    ts = pd.date_range(start, periods=periods, freq=freq, tz="Europe/Rome").tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "value": 10.0, "area": area})
    storage.write_parquet(df, storage.raw_path("entsoe", dataset, area, date.fromisoformat(start[:10])))


def test_prices_table_has_resolution_and_renamed_value() -> None:
    _raw("day_ahead_prices", "IT_NORD", "2025-09-30", 24, "1h")
    _raw("day_ahead_prices", "IT_NORD", "2025-10-01", 96, "15min")
    df = tables.build_table("day_ahead_prices")
    assert list(df.columns) == ["area", "timestamp", "resolution_minutes", "price_eur_mwh"]
    assert sorted(df["resolution_minutes"].unique()) == [15, 60]


def test_partitioned_by_utc_year_and_readable() -> None:
    _raw("load", "IT", "2024-12-31", 48, "1h")
    df = tables.build_table("load")
    written = tables.write_partitioned(df, "load")
    assert sorted(p.name for p in written) == ["2024.parquet", "2025.parquet"]
    assert (paths.processed_dir() / "load" / "2024.parquet").exists()
    back = tables.read_table("load")
    assert len(back) == 48
    assert str(back["timestamp"].dt.tz) == "UTC"


def test_build_electricity_respects_skip() -> None:
    _raw("load", "IT", "2025-01-01", 24, "1h")
    _raw("day_ahead_prices", "IT_NORD", "2025-01-01", 24, "1h")
    rows = tables.build_electricity(skip={"day_ahead_prices"})
    assert rows == {"load": 24, "generation": 0}
    assert not (paths.processed_dir() / "prices").exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/transform/test_tables.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement** — `src/italy_power/transform/tables.py`

```python
"""Processed electricity tables: harmonised, with resolution, partitioned by UTC year."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from italy_power import config, paths, storage
from italy_power.timeutils import add_resolution

TABLES: dict[str, tuple[str, str]] = {
    "day_ahead_prices": ("prices", "price_eur_mwh"),
    "load": ("load", "load_mw"),
    "generation": ("generation", "mw"),
}


def build_table(dataset: str) -> pd.DataFrame:
    _, value_col = TABLES[dataset]
    ds = next(d for d in config.ENTSOE_DATASETS if d.name == dataset)
    frames = [storage.read_raw("entsoe", dataset, area) for area in ds.areas]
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
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/transform/test_tables.py -q`
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/transform tests/transform
git commit -m "feat: build processed electricity tables"
```

---

### Task 12: Interim daily gas and carbon tables

**Files:**
- Create: `src/italy_power/transform/fuels.py`, `tests/transform/test_fuels.py`
- Modify: `tests/validation/test_run.py` (remove the temporary skip mark, if added in Task 10)

**Interfaces:**
- Consumes: raw parquet files from Tasks 6–7, `config.MWH_PER_MMBTU`, `paths.interim_dir`
- Produces:
  - `fuels.worldbank_monthly_eur(wb: pd.DataFrame, fx: pd.DataFrame) -> pd.DataFrame` → `month, eur_mwh` (USD/MMBtu ÷ 0.293071 ÷ monthly mean USD-per-EUR)
  - `fuels.build_gas_daily(ngp: pd.DataFrame, wb_monthly_eur: pd.DataFrame, start: date, end: date, ice: pd.DataFrame | None = None) -> pd.DataFrame` → `date, ttf_eur_mwh, gas_source` with priority `eex_ngp` > `ice` > `worldbank_monthly`; days without any source get `gas_source = "missing"`, NaN price
  - `fuels.build_carbon_daily(auctions: pd.DataFrame, start: date, end: date) -> pd.DataFrame` → `date, eua_eur_t, carbon_source` (`eex_auction` on auction days — mean over that day's auctions — and `eex_auction_carried_forward` otherwise)
  - `fuels.build_fuels(today: date) -> dict[str, int]` → writes `data/interim/gas_daily.parquet`, `data/interim/carbon_daily.parquet`

- [ ] **Step 1: Write the failing test** — `tests/transform/test_fuels.py`

```python
from datetime import date

import pandas as pd
import pytest

from italy_power.transform import fuels


def test_worldbank_monthly_eur_conversion() -> None:
    wb = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "usd_per_mmbtu": [10.0]})
    fx = pd.DataFrame({"date": pd.to_datetime(["2026-10-01", "2026-10-31"]),
                       "usd_per_eur": [1.0, 1.2]})
    out = fuels.worldbank_monthly_eur(wb, fx)
    assert out["eur_mwh"].iloc[0] == pytest.approx(10.0 / 0.293071 / 1.1)


def test_gas_daily_priority_and_missing() -> None:
    ngp = pd.DataFrame({"date": pd.to_datetime(["2026-10-30", "2026-10-31"]),
                        "ttf_eur_mwh": [40.0, 41.0]})
    monthly = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "eur_mwh": [35.0]})
    out = fuels.build_gas_daily(ngp, monthly, date(2026, 10, 29), date(2026, 11, 1))
    assert out["gas_source"].tolist() == ["worldbank_monthly", "eex_ngp", "eex_ngp", "missing"]
    assert out["ttf_eur_mwh"].iloc[:3].tolist() == [35.0, 40.0, 41.0]
    assert pd.isna(out["ttf_eur_mwh"].iloc[3])


def test_gas_daily_uses_ice_before_worldbank() -> None:
    ngp = pd.DataFrame({"date": pd.to_datetime([]), "ttf_eur_mwh": []})
    ice = pd.DataFrame({"date": pd.to_datetime(["2026-10-29"]), "ttf_eur_mwh": [38.0]})
    monthly = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "eur_mwh": [35.0]})
    out = fuels.build_gas_daily(ngp, monthly, date(2026, 10, 29), date(2026, 10, 30), ice=ice)
    assert out["gas_source"].tolist() == ["ice", "worldbank_monthly"]


def test_carbon_daily_mean_and_carry_forward() -> None:
    auctions = pd.DataFrame({
        "date": pd.to_datetime(["2026-11-02", "2026-11-02", "2026-11-04"]),
        "auction": ["DE", "EU", "EU"],
        "price_eur_t": [80.0, 82.0, 84.0],
    })
    out = fuels.build_carbon_daily(auctions, date(2026, 11, 2), date(2026, 11, 5))
    assert out["eua_eur_t"].tolist() == [81.0, 81.0, 84.0, 84.0]
    assert out["carbon_source"].tolist() == [
        "eex_auction", "eex_auction_carried_forward", "eex_auction", "eex_auction_carried_forward",
    ]
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/transform/test_fuels.py -q`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement** — `src/italy_power/transform/fuels.py`

```python
"""Interim daily gas and carbon prices. Written to data/interim (git-ignored) because they
contain values from restricted sources; only derived costs are published (Plan 2)."""

from __future__ import annotations

from datetime import date

import pandas as pd

from italy_power import config, paths, storage


def worldbank_monthly_eur(wb: pd.DataFrame, fx: pd.DataFrame) -> pd.DataFrame:
    fx_month = fx.assign(month=fx["date"].dt.to_period("M").dt.to_timestamp()) \
        .groupby("month")["usd_per_eur"].mean()
    df = wb.join(fx_month, on="month", how="inner")
    df["eur_mwh"] = df["usd_per_mmbtu"] / config.MWH_PER_MMBTU / df["usd_per_eur"]
    return df[["month", "eur_mwh"]].reset_index(drop=True)


def build_gas_daily(
    ngp: pd.DataFrame, wb_monthly_eur: pd.DataFrame, start: date, end: date,
    ice: pd.DataFrame | None = None,
) -> pd.DataFrame:
    days = pd.DataFrame({"date": pd.date_range(start.isoformat(), end.isoformat(), freq="D")})
    days["month"] = days["date"].dt.to_period("M").dt.to_timestamp()
    out = days.merge(wb_monthly_eur, on="month", how="left")
    out["ttf_eur_mwh"] = out["eur_mwh"]
    out["gas_source"] = out["eur_mwh"].notna().map({True: "worldbank_monthly", False: "missing"})
    for name, frame in (("ice", ice), ("eex_ngp", ngp)):  # later sources take priority
        if frame is None or frame.empty:
            continue
        values = out["date"].map(frame.set_index("date")["ttf_eur_mwh"])
        has = values.notna()
        out.loc[has, "ttf_eur_mwh"] = values[has]
        out.loc[has, "gas_source"] = name
    return out[["date", "ttf_eur_mwh", "gas_source"]]


def build_carbon_daily(auctions: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    per_day = auctions.groupby("date")["price_eur_t"].mean()
    days = pd.date_range(min(start.isoformat(), str(per_day.index.min().date())),
                         end.isoformat(), freq="D")
    s = per_day.reindex(days)
    source = s.notna().map({True: "eex_auction", False: "eex_auction_carried_forward"})
    out = pd.DataFrame({"date": days, "eua_eur_t": s.ffill().to_numpy(),
                        "carbon_source": source.to_numpy()})
    return out[out["date"] >= pd.Timestamp(start.isoformat())].reset_index(drop=True)


def build_fuels(today: date) -> dict[str, int]:
    raw = paths.raw_dir()
    wb = pd.read_parquet(raw / "worldbank" / "natural_gas_europe.parquet")
    fx = pd.read_parquet(raw / "ecb" / "usd_eur.parquet")
    ngp_path = raw / "eex_ngp" / "ttf_ngp_history.parquet"
    ngp = pd.read_parquet(ngp_path) if ngp_path.exists() else pd.DataFrame(
        {"date": pd.to_datetime([]), "ttf_eur_mwh": []})
    gas = build_gas_daily(ngp, worldbank_monthly_eur(wb, fx), config.START_DATE, today)
    carbon = build_carbon_daily(pd.read_parquet(raw / "eex_auctions" / "auctions.parquet"),
                                config.START_DATE, today)
    storage.write_parquet(gas, paths.interim_dir() / "gas_daily.parquet")
    storage.write_parquet(carbon, paths.interim_dir() / "carbon_daily.parquet")
    return {"gas_daily": len(gas), "carbon_daily": len(carbon)}
```

- [ ] **Step 4: Run the tests (and re-enable the Task 10 test)**

Remove any `@pytest.mark.skip(reason="needs Task 12")` from `tests/validation/test_run.py`.
Run: `uv run pytest tests/transform tests/validation -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/transform/fuels.py tests/transform/test_fuels.py tests/validation/test_run.py
git commit -m "feat: build interim daily gas and carbon tables"
```

---

### Task 13: Pipeline orchestration and CLI

**Files:**
- Create: `src/italy_power/pipeline.py`, `src/italy_power/cli.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: all connectors, `validation.run.validate_all`, `validation.report.failed_datasets`, `transform.tables.build_electricity`, `transform.fuels.build_fuels`
- Produces:
  - `pipeline.SOURCES = ("entsoe", "worldbank", "ecb", "eex_auctions", "eex_ngp")`
  - `pipeline.fetch(source: str, today: date, refresh: bool = False) -> dict[str, object]`
  - `pipeline.validate(today: date) -> dict[str, int]` (counts by status)
  - `pipeline.build(today: date, allow_fail: bool = False) -> dict[str, int]`
  - CLI `italy-power` with commands `fetch [--source NAME|all] [--refresh]`, `validate`, `build [--allow-fail]`, `all [--refresh] [--allow-fail]`

- [ ] **Step 1: Write the failing test** — `tests/test_cli.py`

```python
from typer.testing import CliRunner

from italy_power import cli, pipeline

runner = CliRunner()


def test_help_lists_commands() -> None:
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0
    for command in ("fetch", "validate", "build", "all"):
        assert command in result.output


def test_fetch_all_sources_calls_each(monkeypatch) -> None:
    called = []
    monkeypatch.setattr(pipeline, "fetch", lambda source, today, refresh=False: called.append(source) or {})
    result = runner.invoke(cli.app, ["fetch"])
    assert result.exit_code == 0
    assert called == list(pipeline.SOURCES)


def test_fetch_rejects_unknown_source() -> None:
    result = runner.invoke(cli.app, ["fetch", "--source", "gme"])
    assert result.exit_code != 0


def test_all_runs_steps_in_order(monkeypatch) -> None:
    steps = []
    monkeypatch.setattr(pipeline, "fetch", lambda source, today, refresh=False: steps.append("fetch") or {})
    monkeypatch.setattr(pipeline, "validate", lambda today: steps.append("validate") or {"fail": 0})
    monkeypatch.setattr(pipeline, "build", lambda today, allow_fail=False: steps.append("build") or {})
    result = runner.invoke(cli.app, ["all"])
    assert result.exit_code == 0
    assert steps == ["fetch"] * len(pipeline.SOURCES) + ["validate", "build"]
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_cli.py -q`
Expected: FAIL — modules not found.

- [ ] **Step 3: Implement** — `src/italy_power/pipeline.py`

```python
"""Pipeline steps used by the CLI: fetch, validate, build."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date

from italy_power import paths
from italy_power.sources import ecb, eex_auctions, eex_ngp, entsoe, worldbank
from italy_power.transform import fuels, tables
from italy_power.validation import report, run

SOURCES = ("entsoe", "worldbank", "ecb", "eex_auctions", "eex_ngp")


def fetch(source: str, today: date, refresh: bool = False) -> dict[str, object]:
    if source == "entsoe":
        return asdict(entsoe.fetch_all(entsoe.make_client(), today, refresh=refresh))
    if source == "worldbank":
        return {"rows": len(worldbank.fetch())}
    if source == "ecb":
        return {"rows": len(ecb.fetch())}
    if source == "eex_auctions":
        return {"rows": len(eex_auctions.fetch(today, refresh=refresh))}
    if source == "eex_ngp":
        return {"rows": len(eex_ngp.fetch(today))}
    raise ValueError(f"unknown source: {source}")


def validate(today: date) -> dict[str, int]:
    results = run.validate_all(today)
    return {s: sum(r.status == s for r in results) for s in ("pass", "warn", "fail")}


def build(today: date, allow_fail: bool = False) -> dict[str, int]:
    results = report.read_report(paths.reports_dir() / "quality.json")
    skip = set() if allow_fail else report.failed_datasets(results)
    rows = tables.build_electricity(skip=skip)
    if allow_fail or "gas" not in skip:
        rows |= fuels.build_fuels(today)
    return rows
```

`src/italy_power/cli.py`:
```python
"""Command-line interface: `italy-power fetch | validate | build | all`."""

from __future__ import annotations

from datetime import date

import typer

from italy_power import pipeline

app = typer.Typer(help="Italy power prices: data pipeline.", no_args_is_help=True)


def _sources(source: str) -> list[str]:
    if source == "all":
        return list(pipeline.SOURCES)
    if source not in pipeline.SOURCES:
        raise typer.BadParameter(f"choose one of: all, {', '.join(pipeline.SOURCES)}")
    return [source]


@app.command()
def fetch(
    source: str = typer.Option("all", help="Source to download, or 'all'."),
    refresh: bool = typer.Option(False, help="Re-download files that already exist."),
) -> None:
    """Download raw data."""
    for name in _sources(source):
        typer.echo(f"[fetch] {name}: {pipeline.fetch(name, date.today(), refresh=refresh)}")


@app.command()
def validate() -> None:
    """Run quality checks and write reports/quality.json."""
    typer.echo(f"[validate] {pipeline.validate(date.today())}")


@app.command()
def build(allow_fail: bool = typer.Option(False, help="Build even if checks failed.")) -> None:
    """Build processed and interim tables."""
    typer.echo(f"[build] {pipeline.build(date.today(), allow_fail=allow_fail)}")


@app.command("all")
def run_all(
    refresh: bool = typer.Option(False, help="Re-download files that already exist."),
    allow_fail: bool = typer.Option(False, help="Build even if checks failed."),
) -> None:
    """Fetch every source, validate, then build."""
    fetch(source="all", refresh=refresh)
    validate()
    build(allow_fail=allow_fail)
```

- [ ] **Step 4: Run the full suite and the linters**

Run: `uv run pytest -q` then `uv run ruff check .` then `uv run ruff format --check .` then `uv run mypy`
Expected: all tests pass; ruff and mypy report no errors (fix any reported issue before committing).

- [ ] **Step 5: Commit**

```bash
git add src/italy_power/pipeline.py src/italy_power/cli.py tests/test_cli.py
git commit -m "feat: add pipeline orchestration and CLI"
```

---

### Task 14: First full run, data documentation and decision records

**Files:**
- Create: `docs/data-sources.md`, `docs/data-dictionary.md`, `docs/adr/0001-free-data-sources-only.md`, `docs/adr/0002-gas-price-sources.md`, `docs/adr/0003-duckdb-on-parquet.md`, `data/processed/**` (generated), `reports/quality.json` (generated)
- Modify: `README.md`, `CHANGELOG.md`

- [ ] **Step 1: Run the pipeline for real**

Run: `uv run italy-power fetch` (expect 30–60 minutes for ENTSO-E: about 1,100 monthly requests)
Then: `uv run italy-power validate`
Expected: a status count like `{'pass': N, 'warn': M, 'fail': 0}`.

- [ ] **Step 2: Review the quality report**

Run: `uv run python -c "from italy_power import paths; from italy_power.validation.report import read_report; [print(r.status, r.check, r.dataset, r.area, '|', r.detail) for r in read_report(paths.reports_dir() / 'quality.json') if r.status != 'pass']"`
For each `warn`/`fail`: decide whether it is a real data issue (document it in `docs/data-sources.md` under "Known data issues") or a check that needs a different threshold (change the threshold in `config.py`, explain why in a code comment, add a test). Do not loosen a check just to make it pass. Re-run `validate` until there are no `fail` results, or until the remaining ones are understood and documented.

- [ ] **Step 3: Build and check sizes**

Run: `uv run italy-power build` then `Get-ChildItem -Recurse data\processed | Measure-Object -Property Length -Sum`
Expected: processed tables written; total size well under 100 MB (GitHub limit is 100 MB per file; each yearly file must be < 20 MB, the pre-commit limit). If generation files are too large, add `compression="zstd"` to `df.to_parquet(...)` in `storage.write_parquet` and rebuild.

- [ ] **Step 4: Write `docs/data-sources.md`**

One section per source with: what we use, URL, resolution and history, access method, licence/terms and how we comply (attribution wording; "derived values only" for EEX/ICE; "not used" for GME with the reason), and "Known data issues" found in Step 2.

- [ ] **Step 5: Write `docs/data-dictionary.md`**

A table per processed and interim table (columns, type, unit, meaning), from the Interfaces of Tasks 5, 11 and 12. Include the product note: TTF day-ahead vs front-month, EEX NGP (daily index for a delivery day), World Bank (monthly average, TTF-based), EUA primary auction vs EUA futures (Ember uses front-December futures — expect small differences).

- [ ] **Step 6: Write ADRs 0001–0003**

Same template as ADR 0004 (Context, Decision, Consequences), one page each:
- 0001: only free sources; GME excluded (personal-use licence, automated-analysis reservation); restricted sources only as derived values.
- 0002: gas price priority EEX NGP > ICE (per ADR 0004) > World Bank monthly; continuous NGP collection; the cross-source check.
- 0003: DuckDB querying Parquet files (committed processed tables, yearly partitions) instead of a database server.

- [ ] **Step 7: Update `README.md` and `CHANGELOG.md`**

README: add sections "What this project does" (the four questions from spec §2), "Data sources" (link to `docs/data-sources.md`), "Pipeline" (the four commands), "Data quality" (link to `reports/quality.json`), and the employer disclaimer kept at the top. CHANGELOG: list the connectors, validation and build under `[Unreleased] / Added`.

- [ ] **Step 8: Commit**

```bash
git add docs README.md CHANGELOG.md data/processed reports/quality.json
git status   # verify: no data/raw, no data/interim, no .env staged
git commit -m "docs: document data sources and add first processed dataset"
```

---

## Manual step for Andrea (outside this plan)

Create a **private** GitHub repository and push `main` (`git remote add origin …` then `git push -u origin main`), then add the `ENTSOE_API_KEY` secret in the repository settings (used by the weekly refresh in Plan 3). Before pushing, set the commit email to the GitHub no-reply address if you prefer not to expose your personal email: `git config user.email "<id>+<username>@users.noreply.github.com"`.
