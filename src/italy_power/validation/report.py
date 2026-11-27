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
