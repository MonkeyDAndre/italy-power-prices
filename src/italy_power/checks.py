"""Release guards run by the refresh workflow before committing."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

EEX_SOURCE = "eex_ngp"


def eex_days(path: Path) -> int:
    """Number of days in a gas_cost_daily table whose gas price comes from EEX."""
    return int((pd.read_parquet(path, columns=["gas_source"])["gas_source"] == EEX_SOURCE).sum())


def eex_history_not_shrunk(old_path: Path, new_path: Path) -> bool:
    """True unless the new table has fewer EEX days than the old one (absent old file passes)."""
    if not Path(old_path).exists():
        return True
    return eex_days(Path(new_path)) >= eex_days(Path(old_path))
