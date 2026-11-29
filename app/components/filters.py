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


def sidebar(default_areas: list[str] | None = None, allow: list[str] | None = None) -> Filters:
    """Area and period filters. Areas are countries (Italy as a whole, no zones): `allow`, or
    every country with prices. By default every option is selected."""
    options = allow if allow is not None else data.countries()
    if default_areas is None:
        default_areas = options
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
    st.sidebar.caption("Times are each country's local time (Greece is one hour ahead of Italy).")
    return Filters(areas=areas or options[:1], start=start, end=end)
