"""Chart titles whose wording follows the plotted data, never a fixed claim."""

from __future__ import annotations

import pandas as pd


def compare(first: float, second: float, higher: str, lower: str, same: str) -> str:
    """Pick the wording by comparing two values; the neutral `same` text when not comparable."""
    if pd.isna(first) or pd.isna(second) or first == second:
        return same
    return higher if first > second else lower


def focus_area(areas: list[str], preferred: str = "IT") -> str | None:
    """The area a title may name: the preferred one if selected, else the only one selected."""
    if preferred in areas:
        return preferred
    return areas[0] if len(areas) == 1 else None
