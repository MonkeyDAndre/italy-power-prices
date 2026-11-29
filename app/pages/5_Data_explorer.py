"""Data explorer: browse, chart and export any published metric table."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
from components import charts, data, theme

from italy_power.metrics.build import METRIC_TABLES

st.set_page_config(page_title="Data explorer", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform, EEX, World Bank; author's calculations"
DISPLAY_ROWS = 5_000
DEFAULT_EXPORT_ROWS = 500_000
TIME_COLUMNS = ("timestamp", "local_date", "date", "month")
DICTIONARY = Path(__file__).resolve().parents[2] / "docs" / "data-dictionary.md"
# Plain-language guide to the metric tables: name, what one row is, what it holds, where it is used.
TABLE_GUIDE: dict[str, tuple[str, str, str, str]] = {
    "prices_hourly": (
        "Hourly prices",
        "one hour of one area",
        "Day-ahead price and electricity demand (load)",
        "Home, Gas vs solar hours",
    ),
    "prices_15min": (
        "15-minute prices",
        "one quarter-hour of one Italian area",
        "Day-ahead price at its native 15-minute resolution, from October 2025",
        "Gas influence (15-minute view)",
    ),
    "mix_hourly": (
        "Hourly generation mix",
        "one hour of one area",
        "Demand and generation by source (solar, wind, gas, fossil, batteries), in MW and as "
        "shares of total generation",
        "Gas vs solar hours, Evening peak",
    ),
    "gas_cost_daily": (
        "Daily gas power cost",
        "one day",
        "Cost of producing one MWh with a typical gas plant (gas, CO₂ and operating costs)",
        "Gas influence",
    ),
    "gas_cost_monthly": (
        "Monthly gas power cost",
        "one month",
        "Monthly mean of the daily gas power cost",
        "Gas influence",
    ),
    "gas_gap_monthly": (
        "Distance to the gas power cost",
        "one month of one area",
        "How far hourly prices sat above or below the gas power cost (10th to 90th percentile)",
        "Gas influence",
    ),
    "gas_influence_hourly": (
        "Gas-influenced hours",
        "one hour of one area",
        "Price, gas power cost of the day and whether the price reached it (gas-influenced)",
        "Gas influence, Home",
    ),
    "gas_influence_15min": (
        "Gas-influenced quarter-hours",
        "one quarter-hour of one Italian area",
        "As gas-influenced hours, on 15-minute prices from October 2025",
        "Gas influence (15-minute view)",
    ),
    "gas_influence_sensitivity": (
        "Gas influence: sensitivity",
        "one month of one area and one assumption",
        "Share of gas-influenced hours with plant efficiency at 45%, 50% and 55%",
        "Gas influence (assumptions and sensitivity)",
    ),
    "daily_spread": (
        "Daily spread and battery value",
        "one day of one area",
        "Gap between the dearest and cheapest hours, and the most a 2- or 4-hour battery could "
        "earn that day",
        "Daily spread, Home",
    ),
    "evening_peak_daily": (
        "Evening peak",
        "one day of one area",
        "Demand, fossil and battery output in the 19:00-20:00 hour",
        "Evening peak, Home",
    ),
    "evening_ramp_daily": (
        "Evening ramp",
        "one day of one area",
        "How fast demand net of solar and wind rises from midday to the evening",
        "Evening peak",
    ),
    "hour_windows_monthly": (
        "Prices by hour window",
        "one month of one area and one window",
        "Average price in solar hours, gas-peak hours and other hours, and hours at zero or "
        "negative prices",
        "Gas vs solar hours",
    ),
    "mix_classes_monthly": (
        "Prices by generation mix",
        "one month of one area and one mix class",
        "Average price in solar-rich and in gas-dependent hours",
        "Gas vs solar hours",
    ),
    "gas_influence_wind_solar": (
        "Gas influence by wind and solar",
        "one year of one area and one wind+solar band",
        "Share of gas-influenced hours by how much of generation came from wind and solar",
        "Gas influence",
    ),
    "daily_profile_seasonal": (
        "Average day by season",
        "one hour of the day of one area, year and season",
        "Average demand and generation by source, hour by hour",
        "Evening peak",
    ),
}


def table_name(table: str) -> str:
    return TABLE_GUIDE[table][0] if table in TABLE_GUIDE else table


def column_guide(table: str) -> str:
    """The table's section of the data dictionary (column, type, unit, meaning)."""
    if not DICTIONARY.exists():
        return ""
    text = DICTIONARY.read_text(encoding="utf-8")
    for section in text.split("\n### ")[1:]:
        heading, _, body = section.partition("\n")
        if f"`{table}`" in heading:
            return body.split("\n## ")[0].strip()
    return ""


def export_rows(raw: str | None) -> int:
    """Row cap for the CSV: the default on a missing or non-numeric value, at least 1."""
    try:
        return max(1, int(str(raw).strip()))
    except ValueError:
        return DEFAULT_EXPORT_ROWS


EXPORT_ROWS = export_rows(os.environ.get("EXPLORER_EXPORT_ROWS"))


def quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def time_expression(column: str, dtype: str) -> str:
    """SQL expression giving the Italian local date of a time column."""
    if "TIME ZONE" in dtype or dtype.startswith("TIMESTAMPTZ"):
        return f"CAST(timezone('Europe/Rome', {quote(column)}) AS DATE)"
    return f"CAST({quote(column)} AS DATE)"


@st.cache_data(show_spinner=False, max_entries=4)
def filtered_csv(  # noqa: PLR0917
    table: str, clause: str, order_by: str, params: tuple[object, ...], cap: int, stamp: int
) -> tuple[bytes, int]:
    """CSV bytes of the filtered rows (and their count); `stamp` invalidates on new data."""
    rows = data.query(f"SELECT * FROM {quote(table)}{clause}{order_by} LIMIT {cap}", list(params))
    return rows.to_csv(index=False).encode("utf-8"), len(rows)


st.title("Data explorer")
st.markdown(
    "Browse any of the published metric tables, chart two of its columns and download the rows "
    "you have filtered. All tables are derived from public data; no raw restricted source "
    "values are included."
)

tables = [t for t in METRIC_TABLES if (data.metrics_dir() / f"{t}.parquet").exists()]
if not tables:
    st.info("No metric tables available.")
    st.stop()

st.subheader("Guide to the tables")
st.dataframe(
    pd.DataFrame(
        [
            {
                "Table": table_name(t),
                "What it contains": TABLE_GUIDE[t][2] if t in TABLE_GUIDE else "",
                "One row is": TABLE_GUIDE[t][1] if t in TABLE_GUIDE else "",
                "Used in": TABLE_GUIDE[t][3] if t in TABLE_GUIDE else "",
                "File name": t,
            }
            for t in tables
        ]
    ),
    hide_index=True,
    width="stretch",
)
st.caption(
    "Choose a table in the sidebar. Area codes: IT is Italy (national price), IT_NORD, "
    "IT_CNOR, IT_CSUD, IT_SUD, IT_CALA, IT_SICI and IT_SARD are the Italian bidding zones; "
    "the others are countries (DE_LU: Germany and Luxembourg, one market)."
)

table = st.sidebar.selectbox("Metric table", tables, format_func=table_name)
if table not in tables:  # SQL is only ever built from a known table name
    st.stop()
schema = data.query(f"DESCRIBE {quote(table)}")
types = dict(zip(schema["column_name"], schema["column_type"].astype(str), strict=True))
columns = list(types)

where: list[str] = []
params: list[object] = []

if "area" in columns:
    areas_in_table = list(data.query(f"SELECT DISTINCT area FROM {quote(table)}")["area"])
    order = {a: i for i, a in enumerate(data.available_areas())}
    areas_in_table.sort(key=lambda a: (order.get(a, len(order)), a))
    areas = st.sidebar.multiselect(
        "Areas",
        areas_in_table,
        default=areas_in_table[:1],
        format_func=lambda a: theme.AREA_LABELS.get(a, a),
    )
    if areas:
        where.append(f"area IN ({', '.join('?' for _ in areas)})")
        params.extend(areas)

time_col = next((c for c in TIME_COLUMNS if c in columns), None)
order_by = ""
if time_col is not None:
    expr = time_expression(time_col, types[time_col])
    bounds = data.query(f"SELECT min({expr}) AS lo, max({expr}) AS hi FROM {quote(table)}")
    lo, hi = bounds["lo"].iloc[0], bounds["hi"].iloc[0]
    if pd.notna(lo) and pd.notna(hi):
        lo, hi = pd.Timestamp(lo).date(), pd.Timestamp(hi).date()
        period = st.sidebar.date_input("Period", value=(lo, hi), min_value=lo, max_value=hi)
        start, end = period if isinstance(period, tuple) and len(period) == 2 else (lo, hi)
        where.append(f"{expr} BETWEEN ? AND ?")
        params.extend([start, end])
    st.sidebar.caption("Periods use Italian local dates (Europe/Rome).")
    order_by = " ORDER BY " + ", ".join(quote(c) for c in (time_col, "area") if c in columns)
else:
    st.sidebar.caption("This table has no date column, so no period filter applies.")

clause = (" WHERE " + " AND ".join(where)) if where else ""
total = int(data.query(f"SELECT count(*) AS n FROM {quote(table)}{clause}", params)["n"].iloc[0])
shown = data.query(f"SELECT * FROM {quote(table)}{clause}{order_by} LIMIT {DISPLAY_ROWS}", params)

st.header(f"{table_name(table)}: {total:,} rows match your filters")
if table in TABLE_GUIDE:
    st.markdown(
        f"{TABLE_GUIDE[table][2]}. One row is {TABLE_GUIDE[table][1]}. File name: `{table}`."
    )
guide_text = column_guide(table)
if guide_text:
    with st.expander("What the columns mean"):
        st.markdown(guide_text)
st.caption(f"Showing the first {min(total, DISPLAY_ROWS):,} rows. Timestamps in the table are UTC.")
if shown.empty:
    st.info("No rows for this selection.")
    st.stop()
st.dataframe(shown, hide_index=True, width="stretch")

# Quick chart
numeric = [
    c
    for c in shown.columns
    if pd.api.types.is_numeric_dtype(shown[c]) and not pd.api.types.is_bool_dtype(shown[c])
]
datelike = [c for c in shown.columns if pd.api.types.is_datetime64_any_dtype(shown[c])]
x_options = [*datelike, *[c for c in numeric if c not in datelike]]
st.subheader("Quick chart")
if not x_options or not numeric:
    st.info("This table has no pair of date or numeric columns to chart.")
else:
    x_default = x_options.index(time_col) if time_col in x_options else 0
    left, right = st.columns(2)
    x = left.selectbox("X column", x_options, index=max(0, x_default))
    y_options = [c for c in numeric if c != x] or numeric
    y = right.selectbox("Y column", y_options, index=0)
    if x in columns and y in columns:  # validated against the table's real columns
        plot = shown[[c for c in dict.fromkeys([x, y, "area"]) if c in shown.columns]]
        plot = plot.dropna(subset=[x, y]).sort_values(x, kind="stable")
        if plot.empty:
            st.info("No values to chart for these columns.")
        else:
            by_area = "area" in plot.columns and (plot["area"] != plot["area"].iloc[0]).any()
            charts.show_chart(
                charts.line(
                    plot,
                    x,
                    y,
                    "area" if by_area else None,
                    f"{y} by {x}, table {table}",
                    f"{y} against {x} for the first {len(shown):,} filtered rows",
                    SOURCE,
                    y,
                    colors=theme.AREA_COLORS,
                ),
                plot,
                f"{table}_quick_chart",
            )

# CSV of the filtered rows
csv_bytes, csv_rows = filtered_csv(
    table,
    clause,
    order_by,
    tuple(params),
    EXPORT_ROWS,
    (data.metrics_dir() / f"{table}.parquet").stat().st_mtime_ns,
)
st.download_button(
    "Download filtered rows (CSV)",
    csv_bytes,
    file_name=f"{table}_filtered.csv",
    mime="text/csv",
)
if total > csv_rows:
    st.caption(
        f"The CSV is capped at the first {csv_rows:,} of {total:,} filtered rows to keep the "
        "download small; narrow the areas or period to export the rest."
    )
else:
    st.caption(f"The CSV contains all {csv_rows:,} filtered rows.")
