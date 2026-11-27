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
    return float((end - start).total_seconds() / 3600)


def add_resolution(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame:
    """Add `resolution_minutes`: the most frequent spacing per group and local day."""
    out = df.sort_values([*group_cols, "timestamp"]).reset_index(drop=True)
    day = out["timestamp"].dt.tz_convert(LOCAL_TZ).dt.date
    spacing = out.groupby(group_cols)["timestamp"].diff().dt.total_seconds().div(60)
    frame = out[group_cols].assign(day=day, spacing=spacing).dropna(subset=["spacing"])
    modes = (
        frame.groupby([*group_cols, "day", "spacing"])
        .size()
        .rename("n")
        .reset_index()
        .sort_values("n")
        .drop_duplicates([*group_cols, "day"], keep="last")
        .drop(columns="n")
        .rename(columns={"spacing": "resolution_minutes"})
    )
    out = out.assign(day=day).merge(modes, on=[*group_cols, "day"], how="left")
    out["resolution_minutes"] = out["resolution_minutes"].fillna(60).astype(int)
    return out.drop(columns="day")
