"""Daily spread: the gap between the dearest and cheapest hours, and what it means for batteries."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components import charts, data, filters, theme

from italy_power import config

st.set_page_config(page_title="Daily spread", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform; author's calculations"
MIN_SCATTER_POINTS = 3


def eur(value: float, digits: int = 0) -> str:
    return "n/a" if pd.isna(value) else f"€{value:,.{digits}f}"


def marks(items: list[str]) -> str:
    return ", ".join("?" for _ in items)


def label(area: str) -> str:
    return theme.AREA_LABELS.get(area, area)


def mean_by_area(year: int) -> pd.Series:
    """Mean daily spread per area in a calendar year (days with a spread only)."""
    out = data.query(
        """
        SELECT area, avg(spread_eur_mwh) AS spread
        FROM daily_spread
        WHERE year(local_date) = ? AND spread_eur_mwh IS NOT NULL
        GROUP BY area
        """,
        [year],
    )
    return out.set_index("area")["spread"]


st.title("The daily price spread")
st.caption(
    "Spread = mean of the 7 highest minus mean of the 7 lowest hourly prices of a day. "
    "Values are simple means over days (the table carries no load weights)."
)

core = data.query(
    "SELECT area, local_date FROM daily_spread WHERE spread_eur_mwh IS NOT NULL",
)
if core.empty:
    st.info("No daily spread data available.")
    st.stop()
it_rows = core[core["area"] == config.ITALY]
latest = (it_rows if not it_rows.empty else core)["local_date"].max()
year = int(latest.year)
this_year = mean_by_area(year)
last_year = mean_by_area(year - 1)
it_now = this_year.get(config.ITALY, float("nan"))
it_before = last_year.get(config.ITALY, float("nan"))
if pd.isna(it_before) or pd.isna(it_now):
    verb = "was"
else:
    verb = "rose to" if it_now > it_before else ("fell to" if it_now < it_before else "was")
others = this_year[this_year.index.isin(config.NEIGHBOURS)].dropna()
head = f"Italy's daily price spread {verb} {eur(it_now)}/MWh in {year}"
if not others.empty:
    top = others.sort_values(ascending=False, kind="stable").index[0]
    head += f"; highest among neighbours: {label(str(top))} at {eur(others[top])}"
st.header(head)
first_day = core[core["local_date"].dt.year == year]["local_date"].min()
st.caption(
    f"Mean of daily spreads, {first_day:%d %b %Y} to {latest:%d %b %Y}"
    + (f"; {year - 1} mean for Italy: {eur(it_before)}/MWh." if pd.notna(it_before) else ".")
)

flt = filters.sidebar(allow=data.countries("daily_spread"))
areas, start, end = flt.areas, flt.start, flt.end
daily = data.query(
    f"""
    SELECT area, local_date, month, spread_eur_mwh, arbitrage_2h_eur_mw, arbitrage_4h_eur_mw,
           solar_share_daily
    FROM daily_spread
    WHERE local_date BETWEEN ? AND ? AND area IN ({marks(areas)})
    ORDER BY area, local_date
    """,
    [start, end, *areas],
)

# 2. Monthly mean spread
st.subheader("Monthly mean spread")
monthly = (
    daily.dropna(subset=["spread_eur_mwh"])
    .groupby(["area", "month"], as_index=False)
    .agg(spread_eur_mwh=("spread_eur_mwh", "mean"), days=("spread_eur_mwh", "size"))
    .sort_values(["area", "month"])
)
if monthly.empty:
    st.info("No spread data for this selection.")
else:
    charts.show_chart(
        charts.line(
            monthly,
            "month",
            "spread_eur_mwh",
            "area",
            f"Monthly mean daily spread, {start:%b %Y} to {end:%b %Y}",
            "Mean over days of (7 highest minus 7 lowest hourly prices), €/MWh",
            SOURCE,
            "€/MWh",
            colors=theme.AREA_COLORS,
        ),
        monthly,
        "daily_spread_monthly",
    )

# 3. Distribution
st.subheader("Distribution of daily spreads")
box_data = daily.dropna(subset=["spread_eur_mwh"])
if box_data.empty:
    st.info("No spread data for this selection.")
else:
    fig = go.Figure()
    for area, part in charts.ordered_groups(box_data, "area"):
        fig.add_trace(
            go.Box(
                y=part["spread_eur_mwh"],
                name=label(str(area)),
                marker={"color": theme.AREA_COLORS.get(str(area), theme.CATEGORICAL[0])},
                boxmean=True,
            )
        )
    fig.update_yaxes(title="€/MWh")
    charts.show_chart(
        charts.finish(
            fig,
            f"Daily spreads by area, {start:%b %Y} to {end:%b %Y}",
            "Box: quartiles and median; dashed line: mean; whiskers: 1.5 x IQR; €/MWh",
            SOURCE,
            hovermode="closest",
        ),
        box_data[["area", "local_date", "spread_eur_mwh"]],
        "daily_spread_distribution",
    )

# 4. Spread vs solar share, one area at a time
st.subheader("Spread and solar share")
scatter_areas = [a for a in areas if a in set(daily["area"])]
if scatter_areas:
    scatter_area = st.selectbox(
        "Area", scatter_areas, index=0, format_func=label, key="scatter_area"
    )
    pts = daily[daily["area"] == scatter_area].dropna(
        subset=["spread_eur_mwh", "solar_share_daily"]
    )
else:
    pts = pd.DataFrame()
if len(pts) < MIN_SCATTER_POINTS:
    st.info("Not enough days with both a spread and a solar share for this selection.")
else:
    x = pts["solar_share_daily"].to_numpy(dtype=float)
    y = pts["spread_eur_mwh"].to_numpy(dtype=float)
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x,
            y=y,
            mode="markers",
            name="Days",
            marker={"color": theme.AREA_COLORS.get(scatter_area, theme.CATEGORICAL[0]), "size": 6},
            hovertemplate="solar share %{x:.0%}: %{y:,.1f}<extra></extra>",
        )
    )
    if np.ptp(x) > 0 and np.ptp(y) > 0:
        slope, intercept = np.polyfit(x, y, 1)
        grid = np.array([x.min(), x.max()])
        fig.add_trace(
            go.Scatter(
                x=grid,
                y=slope * grid + intercept,
                mode="lines",
                name="Least-squares line",
                line={"color": theme.INK_SECONDARY, "width": 2, "dash": "dash"},
                hoverinfo="skip",
            )
        )
        corr = f"correlation {np.corrcoef(x, y)[0, 1]:.2f}"
    else:
        corr = "correlation n/a"
    fig.update_xaxes(title="Daily solar share of generation", tickformat=".0%")
    fig.update_yaxes(title="€/MWh")
    charts.show_chart(
        charts.finish(
            fig,
            f"Daily spread against solar share, {label(scatter_area)}",
            f"{len(pts):,} days, {corr}; least-squares line",
            SOURCE,
            hovermode="closest",
        ),
        pts[["area", "local_date", "solar_share_daily", "spread_eur_mwh"]],
        "daily_spread_vs_solar_share",
    )

# 5. Battery arbitrage
st.subheader("Battery arbitrage: upper bound")
st.markdown(
    "A battery earns from the daily spread by charging when power is cheap and discharging "
    "when it is expensive. To put a value on that, take a battery of **1 MW** of power that "
    "stores either **2 MWh** (a 2-hour battery) or **4 MWh** (a 4-hour battery) and let it make "
    "**one full cycle a day**: it buys in the d cheapest hours of the day and sells in the d "
    "most expensive ones (d = 2 or 4). Charging and discharging lose energy: of every MWh "
    "bought, 85% comes back out. The value of the day is then\n\n"
    "**daily value = 0.85 x sum of the d highest hourly prices - sum of the d lowest hourly "
    "prices**\n\n"
    "in € per MW of battery power. When the spread is too small to cover the 15% lost, the "
    "value is negative and the battery would stay idle that day."
)
ex_year = year if latest.month == 12 and latest.day == 31 else year - 1
ex_days = data.query(
    """
    SELECT local_date, arbitrage_2h_eur_mw AS value FROM daily_spread
    WHERE area = ? AND year(local_date) = ? AND arbitrage_2h_eur_mw IS NOT NULL
    ORDER BY value
    """,
    [config.ITALY, ex_year],
)
if not ex_days.empty:
    ex = ex_days.iloc[len(ex_days) // 2]
    ex_hours = data.query(
        f"""
        SELECT hour({data.LOCAL_TIME}) AS hour, price_eur_mwh AS price FROM prices_hourly
        WHERE area = ? AND CAST({data.LOCAL_TIME} AS DATE) = ? AND price_eur_mwh IS NOT NULL
        ORDER BY price
        """,
        [config.ITALY, ex["local_date"]],
    )
    if len(ex_hours) >= 4:
        low, high = ex_hours.head(2), ex_hours.tail(2).iloc[::-1]

        def hours_text(rows: pd.DataFrame) -> str:
            return " and ".join(
                f"{int(r.hour):02d}:00 ({eur(r.price, 2)})" for r in rows.itertuples()
            )

        st.markdown(
            f"For example, on {ex['local_date']:%d %B %Y}, the median day of {ex_year} for a "
            f"2-hour battery in Italy, the two cheapest hours were {hours_text(low)} and the "
            f"two most expensive {hours_text(high)}. The battery buys 2 MWh for "
            f"{eur(low['price'].sum(), 2)}, sells 0.85 x 2 MWh for "
            f"0.85 x {eur(high['price'].sum(), 2)} = {eur(0.85 * high['price'].sum(), 2)}, "
            f"and keeps {eur(ex['value'], 2)} per MW."
        )
st.markdown(
    "This is an **upper bound**, not a revenue forecast. It assumes the battery knows all "
    "the day's prices in advance, it does not check that the cheap hours come before the "
    "expensive ones, and it ignores battery wear, grid fees, the other services a battery can "
    "sell and the fact that many batteries charging and discharging would themselves narrow "
    "the spread. Read it as the most that the day-ahead price pattern offers, useful to "
    "compare years and countries."
)

arb = daily.copy()
arb["year"] = arb["local_date"].dt.year.astype(str)


def year_label(year: str) -> str:
    covers_all = start <= date(int(year), 1, 1) and end >= date(int(year), 12, 31)
    return year if covers_all else f"{year} (partial)"


st.markdown(
    "The charts add up the daily values over each year, counting idle days as zero: the "
    "most a battery could earn per MW of power in a year. Years not fully inside the "
    "selected period are partial."
)
for column, name, hours in (
    ("arbitrage_2h_eur_mw", "2 h", "2-hour"),
    ("arbitrage_4h_eur_mw", "4 h", "4-hour"),
):
    part = arb.dropna(subset=[column])
    annual = (
        part.assign(value=part[column].clip(lower=0))
        .groupby(["area", "year"], as_index=False)["value"]
        .sum()
        .sort_values(["area", "year"])
    )
    if annual.empty:
        st.info(f"No {name} arbitrage data for this selection.")
        continue
    it_full = annual[
        (annual["area"] == config.ITALY) & (annual["year"].map(year_label) == annual["year"])
    ]
    if it_full.empty:
        arb_title = f"Annual {name} battery arbitrage value per MW, by year and country"
    else:
        last = it_full.iloc[-1]
        arb_title = (
            f"Italy: a {hours} battery could earn at most {eur(last['value'])} per MW "
            f"in {last['year']}"
        )
    charts.show_chart(
        charts.bars(
            annual,
            "year",
            "value",
            "area",
            arb_title,
            "Sum of positive daily values, € per MW of power per year; upper bound",
            SOURCE,
            "€ per MW per year",
            colors=theme.AREA_COLORS,
        ),
        annual.rename(columns={"value": "arbitrage_value_eur_per_mw"}),
        f"daily_spread_{column}",
    )
profitable = (
    arb.dropna(subset=["arbitrage_2h_eur_mw", "arbitrage_4h_eur_mw"])
    .groupby(["area", "year"])
    .agg(
        days=("local_date", "size"),
        profitable_2h=("arbitrage_2h_eur_mw", lambda s: int((s > 0).sum())),
        profitable_4h=("arbitrage_4h_eur_mw", lambda s: int((s > 0).sum())),
    )
    .reset_index()
)

if profitable.empty:
    st.info("No arbitrage data for this selection.")
else:
    profitable["Area"] = profitable["area"].map(label)
    profitable["Year"] = profitable["year"].map(year_label)
    st.markdown(
        "**Days worth a cycle.** How many days per year had a positive value, that is a "
        "spread wide enough to cover the 15% of energy lost in the cycle. On the other days the "
        "battery would stay idle."
    )
    st.dataframe(
        profitable.rename(
            columns={
                "days": "Days with prices",
                "profitable_2h": "Days with positive value, 2 h",
                "profitable_4h": "Days with positive value, 4 h",
            }
        )[
            [
                "Area",
                "Year",
                "Days with prices",
                "Days with positive value, 2 h",
                "Days with positive value, 4 h",
            ]
        ],
        hide_index=True,
        width="stretch",
    )
