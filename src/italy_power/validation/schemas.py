"""Declared structure of raw tables (pandera)."""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

from italy_power.validation.checks import CheckResult


def _utc_timestamp(series: pd.Series) -> bool:
    """Accept datetime64[ns, UTC] and datetime64[us, UTC] alike."""
    dtype = series.dtype
    return isinstance(dtype, pd.DatetimeTZDtype) and str(dtype.tz) == "UTC"


_TIMESTAMP = pa.Column(
    nullable=False,
    checks=pa.Check(_utc_timestamp, element_wise=False, error="timestamp must be tz-aware UTC"),
)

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


def check_schema(
    df: pd.DataFrame, schema: pa.DataFrameSchema, dataset: str, area: str
) -> list[CheckResult]:
    try:
        schema.validate(df, lazy=True)
    except (pa.errors.SchemaErrors, pa.errors.SchemaError) as exc:
        return [CheckResult("schema", dataset, area, "fail", str(exc).splitlines()[0][:300])]
    return [CheckResult("schema", dataset, area, "pass", "matches declared schema")]
