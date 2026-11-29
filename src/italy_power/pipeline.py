"""Pipeline steps used by the CLI: fetch, validate, build."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date

from italy_power import config, http, paths, replication
from italy_power.metrics.build import build_metrics
from italy_power.sources import ecb, eex_auctions, eex_ngp, entsoe, worldbank
from italy_power.transform import fuels, tables
from italy_power.validation import report, run

SOURCES = ("entsoe", "worldbank", "ecb", "eex_auctions", "eex_ngp")


def fetch(source: str, today: date, refresh: bool = False) -> dict[str, object]:
    if source == "entsoe":
        return asdict(
            entsoe.fetch_all(
                entsoe.make_client(),
                today,
                refresh=refresh,
                workers=config.ENTSOE_WORKERS,
                limiter=http.RateLimiter(config.ENTSOE_MAX_REQUESTS_PER_MIN),
            )
        )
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
    quality_path = paths.reports_dir() / "quality.json"
    if not quality_path.exists():
        raise RuntimeError(f"{quality_path} not found: run `italy-power validate` before `build`.")
    results = report.read_report(quality_path)
    skip = set() if allow_fail else report.failed_datasets(results)
    rows = tables.build_electricity(skip=skip)
    if allow_fail or "gas" not in skip:
        rows |= fuels.build_fuels(today)
    # Remember what was skipped: `metrics` must not mix freshly built and stale tables.
    status = paths.interim_dir() / "build_status.json"
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps({"skipped": sorted(skip)}), encoding="utf-8")
    return rows


def metrics(allow_incomplete: bool = False) -> dict[str, int]:
    """Compute metric tables; refuse when the last build skipped datasets."""
    status = paths.interim_dir() / "build_status.json"
    if not status.exists():
        raise RuntimeError("no build found: run `italy-power build` before `metrics`.")
    skipped = json.loads(status.read_text(encoding="utf-8"))["skipped"]
    if skipped and not allow_incomplete:
        raise RuntimeError(
            f"the last build skipped {', '.join(skipped)} because of failed checks, so metrics "
            "would mix new and stale tables. Fix the data, or pass --allow-incomplete."
        )
    return build_metrics()


def replicate() -> list[dict[str, object]]:
    return replication.run_replication()
