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


def check_duplicates(
    df: pd.DataFrame, dataset: str, area: str, keys: list[str]
) -> list[CheckResult]:
    n = int(df.duplicated(keys).sum())
    status: Status = "fail" if n else "pass"
    return [CheckResult("duplicates", dataset, area, status, f"{n} duplicated rows on {keys}")]


def check_coverage(
    df: pd.DataFrame, dataset: str, area: str, start: date, end: date
) -> list[CheckResult]:
    local = df["timestamp"].dt.tz_convert(config.LOCAL_TZ)
    first, last = local.min().date(), local.max().date()
    late_start = first > start
    early_end = (end - last).days > 2
    status: Status = "warn" if late_start or early_end else "pass"
    return [
        CheckResult(
            "coverage",
            dataset,
            area,
            status,
            f"data from {first} to {last}; expected {start} to {end}",
        )
    ]


def _missing_by_day(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame:
    with_res = (
        add_resolution(df, group_cols)
        if group_cols
        else add_resolution(df.assign(_g=0), ["_g"]).drop(columns="_g")
    )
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
    grid = (
        per_day[group_cols].drop_duplicates().merge(calendar, how="cross")
        if group_cols
        else calendar
    )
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
    status: Status = (
        "pass" if missing == 0 else ("warn" if share <= config.MISSING_FAIL_SHARE else "fail")
    )
    worst = per_day.nlargest(3, "missing")
    worst = worst[worst["missing"] > 0]
    where = "; ".join(
        " ".join(str(r[c]) for c in [*groups, "day"]) + f": {r['missing']} missing"
        for _, r in worst.iterrows()
    )
    detail = f"{missing} of {expected} intervals missing ({share:.3%})" + (
        f"; worst: {where}" if where else ""
    )
    return [CheckResult("completeness", dataset, area, status, detail)]


def check_type_coverage(df: pd.DataFrame, dataset: str, area: str) -> list[CheckResult]:
    """Informational: how sparse each (psr_type, direction) series is within the area."""
    total = df["timestamp"].nunique()
    share = (df.groupby(["psr_type", "direction"])["timestamp"].nunique() / total).sort_values()
    lowest = ", ".join(f"{p} {d}: {v:.1%}" for (p, d), v in share.head(5).items())
    detail = f"{len(share)} series; lowest coverage: {lowest}"
    return [CheckResult("type_coverage", dataset, area, "pass", detail)]


def check_categories_present(
    df: pd.DataFrame,
    dataset: str,
    area: str,
    required: tuple[str, ...] = ("Solar", "Fossil Gas"),
) -> list[CheckResult]:
    missing = [t for t in required if not (df["psr_type"] == t).any()]
    if missing:
        return [
            CheckResult(
                "categories_present", dataset, area, "warn", f"no rows for: {', '.join(missing)}"
            )
        ]
    return [
        CheckResult(
            "categories_present",
            dataset,
            area,
            "pass",
            f"all required types: {', '.join(required)}",
        )
    ]


def check_resolution(
    df: pd.DataFrame, dataset: str, area: str, group_cols: list[str] | None = None
) -> list[CheckResult]:
    # Long tables with several series per timestamp (generation) must be measured per series,
    # otherwise the spacing between rows of the same timestamp is 0 minutes.
    if group_cols:
        with_res = add_resolution(df, group_cols)
    else:
        with_res = add_resolution(df.assign(_g=0), ["_g"])
    day = with_res["timestamp"].dt.tz_convert(config.LOCAL_TZ).dt.date
    per_day = with_res.assign(day=day).groupby("day")["resolution_minutes"].min()
    changes = per_day[per_day.ne(per_day.shift())].iloc[1:]
    seen = sorted(set(per_day))
    switches = ", ".join(f"{d} -> {m} min" for d, m in changes.items()) or "none"
    return [
        CheckResult(
            "resolution",
            dataset,
            area,
            "pass",
            f"resolutions seen: {seen} minutes; switches: {switches}",
        )
    ]


def check_range(
    df: pd.DataFrame, dataset: str, area: str, low: float, high: float, *, column: str = "value"
) -> list[CheckResult]:
    bad = df[(df[column] < low) | (df[column] > high)]
    status: Status = "fail" if len(bad) else "pass"
    detail = f"{len(bad)} values outside [{low}, {high}]"
    if len(bad):
        detail += f"; e.g. {bad[column].iloc[0]} at {bad['timestamp'].iloc[0]}"
    return [CheckResult("range", dataset, area, status, detail)]


def _hourly_sum(df: pd.DataFrame) -> pd.Series:
    return (
        df.assign(hour=df["timestamp"].dt.floor("h"))
        .groupby(["hour", "area"])["value"]
        .mean()
        .groupby("hour")
        .sum()
    )


def check_zonal_load_sum(zonal: pd.DataFrame, national: pd.DataFrame) -> list[CheckResult]:
    zones, italy = _hourly_sum(zonal), _hourly_sum(national)
    joined = pd.concat({"zones": zones, "italy": italy}, axis=1).dropna()
    gap = ((joined["zones"] - joined["italy"]).abs() / joined["italy"]).median()
    status: Status = "warn" if gap > config.ZONAL_LOAD_TOLERANCE else "pass"
    return [
        CheckResult(
            "zonal_load_sum",
            "load",
            "IT",
            status,
            f"median relative gap between sum of zones and Italy: {gap:.2%} "
            f"over {len(joined)} hours",
        )
    ]


def check_gas_cross_source(
    daily: pd.DataFrame, monthly_eur: pd.DataFrame, source_name: str
) -> list[CheckResult]:
    d = daily.assign(month=daily["date"].dt.to_period("M").dt.to_timestamp())
    stats = d.groupby("month")["ttf_eur_mwh"].agg(["mean", "size"])
    stats = stats[stats["size"] >= 15]
    joined = stats.join(monthly_eur.set_index("month")["eur_mwh"], how="inner")
    if joined.empty:
        return [
            CheckResult(
                "gas_cross_source", "gas", source_name, "pass", "no month with both sources yet"
            )
        ]
    joined["gap"] = (joined["mean"] - joined["eur_mwh"]).abs() / joined["eur_mwh"]
    worst = joined["gap"].max()
    status: Status = "warn" if worst > config.GAS_CROSS_CHECK_TOLERANCE else "pass"
    months = ", ".join(f"{m:%Y-%m}: {g:.1%}" for m, g in joined["gap"].items())
    return [
        CheckResult(
            "gas_cross_source", "gas", source_name, status, f"monthly gap vs World Bank: {months}"
        )
    ]
