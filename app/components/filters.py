"""Shared sidebar filters."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import streamlit as st

from components import data, theme


@dataclass(frozen=True)
class Filters:
    areas: list[str]
    start: date
    end: date


def sidebar(default_areas: list[str], allow: list[str] | None = None) -> Filters:
    options = [a for a in data.available_areas() if allow is None or a in allow]
    lo, hi = data.date_range()
    st.sidebar.header("Filters")
    areas = st.sidebar.multiselect(
        "Areas",
        options,
        default=[a for a in default_areas if a in options],
        format_func=lambda a: theme.AREA_LABELS.get(a, a),
    )
    period = st.sidebar.date_input("Period", value=(lo, hi), min_value=lo, max_value=hi)
    start, end = period if isinstance(period, tuple) and len(period) == 2 else (lo, hi)
    st.sidebar.caption("All times are Italian local time (Europe/Rome).")
    return Filters(areas=areas or options[:1], start=start, end=end)
