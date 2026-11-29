"""Evening peak: battery and fossil shares of demand, the duck curve, the evening ramp."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
from components import charts, data, filters, theme, titles

from italy_power import config

st.set_page_config(page_title="Evening peak", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform; author's calculations"
SEASON_ORDER = ["winter", "spring", "summer", "autumn"]
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PROFILE_SERIES = {
    "load_mw": ("Load", theme.SOURCE_COLORS["load"]),
    "solar_mw": ("Solar", theme.SOURCE_COLORS["solar"]),
    "wind_mw": ("Wind", theme.SOURCE_COLORS["wind"]),
    "gas_mw": ("Gas", theme.SOURCE_COLORS["gas"]),
    "battery_mw": ("Battery discharge", theme.SOURCE_COLORS["battery"]),
}

# Shares are ratios of sums. The fossil share counts only days where fossil and load are both
# reported; the battery share only days where battery and load are both reported (batteries
# exist in ENTSO-E data only once storage is reported, so the denominator excludes earlier days).
SHARES_SQL = """
    sum(fossil_mw) FILTER (WHERE load_mw IS NOT NULL)
      / nullif(sum(load_mw) FILTER (WHERE fossil_mw IS NOT NULL), 0) AS fossil_share,
    sum(battery_mw) FILTER (WHERE load_mw IS NOT NULL)
      / nullif(sum(load_mw) FILTER (WHERE battery_mw IS NOT NULL), 0) AS battery_share
"""


def pct(value: float, digits: int = 0) -> str:
    return "n/a" if pd.isna(value) else f"{value:.{digits}%}"


def marks(items: list[str]) -> str:
    return ", ".join("?" for _ in items)


def label(area: str) -> str:
    return theme.AREA_LABELS.get(area, area)


def half_year(latest: date) -> tuple[date, date, str]:
    first_half = latest.month <= 6
    start = date(latest.year, 1 if first_half else 7, 1)
    end = date(latest.year, 6, 30) if first_half else date(latest.year, 12, 31)
    name = f"H{1 if first_half else 2} {latest.year}"
    return start, end, name if latest >= end else f"{name} to date"


def distinct_areas(table: str, allowed: list[str]) -> list[str]:
    found = set(data.query(f"SELECT DISTINCT area FROM {table}")["area"])
    return [a for a in allowed if a in found]


st.title("The evening peak")
st.caption("Who supplies Italy's demand at 19-20h, when solar output has gone.")

core = data.query("SELECT area, max(local_date) AS last FROM evening_peak_daily GROUP BY area")
if core.empty:
    st.info("No evening peak data available.")
    st.stop()
it_rows = core[core["area"] == config.ITALY]
latest = (it_rows if not it_rows.empty else core)["last"].max().date()

h_start, h_end, period = half_year(latest)
head = data.query(
    f"SELECT {SHARES_SQL} FROM evening_peak_daily WHERE area = 'IT' AND local_date BETWEEN ? AND ?",
    [h_start, h_end],
).iloc[0]
st.header(
    f"Batteries met {pct(head['battery_share'], 1)} of Italy's evening-peak demand in {period}, "
    f"fossil plants {pct(head['fossil_share'])}"
)
st.caption(
    "Shares of load at 19-20h local time, ratio of sums over the days of the period. "
    "The battery share counts only days with battery data."
)

allowed = data.countries("evening_peak_daily")
flt = filters.sidebar(allow=allowed)
areas, start, end = flt.areas, flt.start, flt.end

# 2. Monthly shares: two charts, never a dual axis
st.subheader("Monthly shares of evening-peak demand")
st.markdown(
    "The evening peak is the hour from 19:00 to 20:00 local time: solar output has gone and "
    "demand is still high, so other sources must cover it. The two charts show, month by month, "
    "the share of that hour's demand met by **batteries** discharging and by **fossil plants** "
    "(gas, coal and oil). Each share is a ratio of sums: the output at 19-20h summed over the "
    "days of the month, divided by the load summed over the same days, not an average of daily "
    "shares. Battery output appears in ENTSO-E data only once storage is reported, so the "
    "battery share is missing for earlier months and covers only days with battery data."
)
monthly = data.query(
    f"""
    SELECT area, month, {SHARES_SQL}
    FROM evening_peak_daily
    WHERE local_date BETWEEN ? AND ? AND area IN ({marks(areas)})
    GROUP BY area, month ORDER BY month, area
    """,
    [start, end, *areas],
)
for column, name, text in (
    ("battery_share", "battery", "Batteries"),
    ("fossil_share", "fossil", "Fossil plants"),
):
    part = monthly.dropna(subset=[column])
    if part.empty:
        st.info(f"No {name} data for this selection.")
        continue
    focus = titles.focus_area(list(part["area"].unique()), config.ITALY)
    if focus is None:
        share_title = f"Monthly {name} share of evening-peak demand, by area"
    else:
        last = part[part["area"] == focus].iloc[-1]
        share_title = (
            f"{text} supplied {pct(last[column], 1)} of {label(focus)}'s evening "
            f"peak in {last['month']:%B %Y}"
        )
    charts.show_chart(
        charts.line(
            part,
            "month",
            column,
            "area",
            share_title,
            f"Monthly {name} share of 19-20h demand, ratio of sums",
            SOURCE,
            "Share of demand",
            colors=theme.AREA_COLORS,
            percent=True,
        ),
        part[["area", "month", column]].rename(columns={column: f"{name}_share_of_demand"}),
        f"evening_peak_{name}_share",
    )

# 3. Duck curve
st.subheader("Daily profile by hour")
st.markdown(
    "The average day of a season: load and the output of solar, wind, gas and batteries, hour "
    "by hour. Solar fills the middle of the day and fades in the afternoon, while load stays "
    "high into the evening: what solar leaves uncovered after sunset is met mostly by gas. "
    "Choose the country, year and season below; this chart does not follow the period filter."
)
profile = pd.DataFrame()
duck_area = config.ITALY
profile_areas = distinct_areas("daily_profile_seasonal", allowed)
if profile_areas:
    c1, c2, c3 = st.columns(3)
    duck_area = c1.selectbox("Area", profile_areas, index=0, format_func=label, key="duck_area")
    area_rows = data.query(
        "SELECT DISTINCT year, season FROM daily_profile_seasonal WHERE area = ?", [duck_area]
    )
    years = sorted(int(y) for y in area_rows["year"].unique())
    year_sel = c2.selectbox("Year", years, index=len(years) - 1, key="duck_year")
    present = set(area_rows["season"])
    seasons = [s for s in SEASON_ORDER if s in present] or sorted(present)
    default_season = seasons.index("summer") if "summer" in seasons else len(seasons) - 1
    season_sel = c3.selectbox("Season", seasons, index=default_season, key="duck_season")
    profile = data.query(
        "SELECT * FROM daily_profile_seasonal WHERE area = ? AND year = ? AND season = ? "
        "ORDER BY local_hour",
        [duck_area, year_sel, season_sel],
    )
if profile.empty:
    st.info("No daily profile for this selection.")
else:
    shown = [c for c in PROFILE_SERIES if profile[c].notna().any()]
    long = profile.melt(id_vars="local_hour", value_vars=shown, var_name="source", value_name="mw")
    long["series"] = long["source"].map(lambda c: PROFILE_SERIES[c][0])
    fig = charts.line(
        long,
        "local_hour",
        "mw",
        "series",
        f"Daily profile, {label(duck_area)}, {season_sel} {year_sel}",
        "Mean power by local hour, MW",
        SOURCE,
        "MW",
        colors=dict(PROFILE_SERIES.values()),
    )
    charts.set_x_title(fig, "Local hour (hour beginning)", dtick=2)
    charts.show_chart(
        fig,
        profile[["local_hour", *shown]].rename(columns={"local_hour": "local_hour_beginning"}),
        "evening_peak_daily_profile",
    )
    if "battery_mw" not in shown:
        st.caption("Battery discharge is not reported for this selection.")

# 4. Evening ramp
st.subheader("Evening ramp")
st.markdown(
    "How fast the rest of the system must ramp up as the sun sets. **Net load** is load minus "
    "solar and wind output: the demand left for gas, hydro, imports and batteries. For each day "
    "the ramp is the rise of net load from its lowest hour between 10:00 and 17:00 to its "
    "highest hour between 16:00 and 23:00, divided by the hours between them; the chart shows "
    "the monthly average, one line per year. A steeper ramp means flexible plants and storage "
    "must ramp up faster. This chart does not follow the period filter."
)
ramp = pd.DataFrame()
ramp_area = config.ITALY
ramp_areas = distinct_areas("evening_ramp_daily", allowed)
if ramp_areas:
    ramp_area = st.selectbox("Area", ramp_areas, index=0, format_func=label, key="ramp_area")
    ramp = data.query(
        """
        SELECT CAST(year(local_date) AS VARCHAR) AS year, month(local_date) AS month_no,
               avg(ramp_mw_per_hour) AS ramp_mw_per_hour
        FROM evening_ramp_daily
        WHERE area = ? AND ramp_mw_per_hour IS NOT NULL
        GROUP BY ALL ORDER BY 1, 2
        """,
        [ramp_area],
    )
if ramp.empty:
    st.info("No evening ramp data for this selection.")
else:
    ramp["month"] = ramp["month_no"].map(lambda m: MONTH_NAMES[m - 1])
    year_colors = {
        y: theme.CATEGORICAL[i % len(theme.CATEGORICAL)]
        for i, y in enumerate(sorted(ramp["year"].unique()))
    }
    fig = charts.line(
        ramp,
        "month",
        "ramp_mw_per_hour",
        "year",
        f"Evening net-load ramp by month, {label(ramp_area)}",
        "Mean ramp of net load (load - solar - wind) from the midday trough to the evening "
        "peak, MW per hour",
        SOURCE,
        "MW per hour",
        colors=year_colors,
    )
    fig.update_xaxes(categoryorder="array", categoryarray=MONTH_NAMES)
    charts.show_chart(
        fig,
        ramp[["year", "month", "ramp_mw_per_hour"]],
        "evening_peak_ramp",
    )
