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
from components import benchmarks, charts, data, filters, theme

from italy_power import config
from italy_power.metrics.spread import MACSE_CYCLES

st.set_page_config(page_title="Daily spread", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform; author's calculations"
DEFAULT_AREAS = [config.ITALY, "IT_SICI", "IT_SARD", "IT_NORD"]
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
zones = this_year[this_year.index.isin(config.ITALIAN_ZONES)]
head = f"Italy's daily price spread {verb} {eur(it_now)}/MWh in {year}"
if not zones.empty:
    top = zones.sort_values(ascending=False, kind="stable").index[0]
    head += f"; {label(str(top))} reached {eur(zones[top])}"
st.header(head)
first_day = core[core["local_date"].dt.year == year]["local_date"].min()
st.caption(
    f"Mean of daily spreads, {first_day:%d %b %Y} to {latest:%d %b %Y}"
    + (f"; {year - 1} mean for Italy: {eur(it_before)}/MWh." if pd.notna(it_before) else ".")
)

allowed = [a for a in [config.ITALY, *config.ITALIAN_ZONES] if a in set(core["area"])]
flt = filters.sidebar(DEFAULT_AREAS, allow=allowed)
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
            "Mean over days of (7 highest minus 7 lowest hourly prices), EUR/MWh",
            SOURCE,
            "EUR/MWh",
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
    for area, part in box_data.groupby("area", sort=False):
        fig.add_trace(
            go.Box(
                y=part["spread_eur_mwh"],
                name=label(str(area)),
                marker={"color": theme.AREA_COLORS.get(str(area), theme.CATEGORICAL[0])},
                boxmean=True,
            )
        )
    fig.update_yaxes(title="EUR/MWh")
    charts.show_chart(
        charts.finish(
            fig,
            f"Daily spreads by area, {start:%b %Y} to {end:%b %Y}",
            "Box: quartiles and median; dashed line: mean; whiskers: 1.5 x IQR; EUR/MWh",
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
    fig.update_yaxes(title="EUR/MWh")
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
arb = daily.copy()
arb["year"] = arb["local_date"].dt.year.astype(str)
st.caption(
    "Upper bound: perfect foresight, one cycle per day, 85 % round-trip efficiency; "
    "not a revenue forecast. Annual value = sum of the positive daily values per MW of power "
    "within the selected period (the first and last year may be partial)."
)
for column, name in (("arbitrage_2h_eur_mw", "2 h"), ("arbitrage_4h_eur_mw", "4 h")):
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
    charts.show_chart(
        charts.bars(
            annual,
            "year",
            "value",
            "area",
            f"Annual {name} battery arbitrage value per MW, by year and area",
            "Sum of positive daily values, EUR per MW of power; upper bound",
            SOURCE,
            "EUR per MW per year",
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


def threshold_mark(count: int) -> str:
    return f"reaches {MACSE_CYCLES}" if count >= MACSE_CYCLES else f"below {MACSE_CYCLES}"


def year_label(year: str) -> str:
    covers_all = start <= date(int(year), 1, 1) and end >= date(int(year), 12, 31)
    return year if covers_all else f"{year} (partial)"


if profitable.empty:
    st.info("No arbitrage data for this selection.")
else:
    profitable["Area"] = profitable["area"].map(label)
    profitable["Year"] = profitable["year"].map(year_label)
    profitable["2 h vs threshold"] = profitable["profitable_2h"].map(threshold_mark)
    profitable["4 h vs threshold"] = profitable["profitable_4h"].map(threshold_mark)
    st.markdown("**Profitable days per year** (daily value above zero)")
    st.dataframe(
        profitable.rename(
            columns={
                "days": "Days",
                "profitable_2h": "Profitable days, 2 h",
                "profitable_4h": "Profitable days, 4 h",
            }
        )[
            [
                "Area",
                "Year",
                "Days",
                "Profitable days, 2 h",
                "2 h vs threshold",
                "Profitable days, 4 h",
                "4 h vs threshold",
            ]
        ],
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"Ember mentions a break-even of about {MACSE_CYCLES} cycles a year for storage under "
        "Italy's MACSE auctions. With one cycle per day, a battery can run at most one profitable "
        "cycle per profitable day; the table shows how many such days each area had per year "
        "(partial years marked)."
    )


# 6. Benchmarks
benchmarks.panel(["R1", "R2"])
