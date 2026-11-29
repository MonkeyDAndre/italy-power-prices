"""Gas influence: how often gas sets the price, by area, month and hour."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components import benchmarks, charts, data, filters, theme, titles

st.set_page_config(page_title="Gas influence", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform, EEX, World Bank; author's calculations"
NAN = float("nan")


def pct(value: float, digits: int = 0) -> str:
    return "n/a" if pd.isna(value) else f"{value:.{digits}%}"


def eur(value: float) -> str:
    return "n/a" if pd.isna(value) else f"€{value:,.0f}/MWh"


def marks(areas: list[str]) -> str:
    return ", ".join("?" for _ in areas)


def share_for(year: int, areas: list[str]) -> pd.DataFrame:
    return data.query(
        f"""
        SELECT area, avg(CAST(influenced AS DOUBLE)) AS share
        FROM gas_influence_hourly
        WHERE year(local_date) = ? AND area IN ({marks(areas)}) GROUP BY area
        """,
        [year, *areas],
    )


def avg_prices(year: int, area: str) -> tuple[float, float]:
    row = data.query(
        """
        SELECT sum(price_eur_mwh * load_mw)
                 / nullif(sum(load_mw) FILTER (WHERE price_eur_mwh IS NOT NULL), 0) AS weighted,
               avg(price_eur_mwh) AS simple
        FROM prices_hourly WHERE area = ? AND year(timezone('Europe/Rome', timestamp)) = ?
        """,
        [area, year],
    ).iloc[0]
    return float(row["weighted"]), float(row["simple"])


st.title("Gas influence")
st.caption("Share of hours in which the day-ahead price is at or above the gas power cost.")

last_days = data.query(
    "SELECT year(local_date) AS y, max(local_date) AS last FROM gas_influence_hourly GROUP BY y"
)
if last_days.empty:
    st.info("No gas influence data available.")
    st.stop()
full = last_days[last_days["last"].apply(lambda d: d.month == 12 and d.day == 31)]
year = int(full["y"].max()) if not full.empty else int(last_days["y"].max())
year_label = f"{year}" if not full.empty else f"{year} to date"

head = share_for(year, ["IT", "ES"]).set_index("area")["share"]
st.header(
    f"Gas sets the bar in Italy in {pct(head.get('IT', NAN))} of hours in {year_label}, "
    f"against {pct(head.get('ES', NAN))} in Spain"
)
it_w, it_s = avg_prices(year, "IT")
es_w, es_s = avg_prices(year, "ES")
st.caption(
    f"Average day-ahead price {year_label}, load-weighted (primary) and simple mean: "
    f"Italy {eur(it_w)} and {eur(it_s)}; Spain {eur(es_w)} and {eur(es_s)}."
)

flt = filters.sidebar(["IT", "ES"])
areas, start, end = flt.areas, flt.start, flt.end
fine = st.sidebar.toggle("15-minute prices (from Oct 2025)", value=False)
table = "gas_influence_15min" if fine else "gas_influence_hourly"
unit_word = "15-minute" if fine else "hourly"
label = {a: theme.AREA_LABELS.get(a, a) for a in areas}

# 2. Monthly share
monthly = data.query(
    f"""
    SELECT area, month, avg(CAST(influenced AS DOUBLE)) AS share, count(*) AS intervals
    FROM {table}
    WHERE local_date BETWEEN ? AND ? AND area IN ({marks(areas)})
    GROUP BY area, month ORDER BY month
    """,
    [start, end, *areas],
)
if monthly.empty:
    st.info("No data for this selection.")
else:
    it_rows = monthly[monthly["area"] == "IT"]
    it_share = (it_rows["share"] * it_rows["intervals"]).sum() / it_rows["intervals"].sum()
    monthly_title = (
        "Share of intervals with price at or above gas power cost, by month"
        if pd.isna(it_share)
        else f"Gas set the price in {pct(it_share)} of Italian {unit_word} intervals "
        "in the selected period"
    )
    charts.show_chart(
        charts.line(
            monthly,
            "month",
            "share",
            "area",
            monthly_title,
            f"Monthly share of {unit_word} intervals with price at or above gas power cost",
            SOURCE,
            "Share of intervals",
            colors=theme.AREA_COLORS,
            percent=True,
        ),
        monthly.rename(columns={"share": "share_of_intervals"}),
        "gas_influence_monthly",
    )

# 3. Heatmap
st.subheader("When gas sets the price")
hm_area = st.selectbox(
    "Area for the heatmap",
    ["IT", *[a for a in data.available_areas() if a != "IT"]],
    format_func=lambda a: theme.AREA_LABELS.get(a, a),
)
hm = data.query(
    f"""
    SELECT strftime(month, '%Y-%m') AS month, local_hour,
           avg(CAST(influenced AS DOUBLE)) AS share
    FROM {table} WHERE area = ? AND local_date BETWEEN ? AND ? GROUP BY ALL
    """,
    [hm_area, start, end],
)
if hm.empty:
    st.info("No data for this selection.")
else:
    grid = hm.pivot_table(index="month", columns="local_hour", values="share").sort_index()
    charts.show_chart(
        charts.heatmap(
            grid,
            f"{theme.AREA_LABELS.get(hm_area, hm_area)}: share of gas-set prices by month and hour",
            f"Share of {unit_word} intervals at or above gas power cost, by month and local hour",
            SOURCE,
            "Share",
        ),
        grid.rename(columns=lambda h: f"share_hour_{h}").reset_index(),
        "gas_influence_heatmap",
    )

# 4. Gap distribution
st.subheader("Distance to the gas power cost")
gap_area = st.selectbox(
    "Area for the gap distribution",
    ["IT", *[a for a in data.available_areas() if a != "IT"]],
    format_func=lambda a: theme.AREA_LABELS.get(a, a),
    key="gap_area",
)
gap = data.query(
    """
    SELECT month, q10, q50, q90 FROM gas_gap_monthly
    WHERE area = ? AND month BETWEEN date_trunc('month', CAST(? AS DATE)) AND ? ORDER BY month
    """,
    [gap_area, start, end],
)
if gap.empty:
    st.info("No gap data for this selection.")
else:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=gap["month"], y=gap["q90"], mode="lines", line={"width": 0}, showlegend=False)
    )
    fig.add_trace(
        go.Scatter(
            x=gap["month"],
            y=gap["q10"],
            mode="lines",
            line={"width": 0},
            fill="tonexty",
            fillcolor="rgba(37,125,224,0.18)",
            name="10th-90th percentile",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=gap["month"],
            y=gap["q50"],
            mode="lines",
            line={"width": 2, "color": theme.BLUE},
            name="Median",
            hovertemplate="%{y:,.1f}",
        )
    )
    fig.update_yaxes(title="€/MWh")
    charts.show_chart(
        charts.finish(
            fig,
            f"{theme.AREA_LABELS.get(gap_area, gap_area)}: hourly price minus gas power cost",
            "Monthly median and 10th-90th percentile of hourly price minus gas power cost, €/MWh",
            SOURCE,
        ),
        gap.rename(columns={"q10": "q10_eur_mwh", "q50": "median_eur_mwh", "q90": "q90_eur_mwh"}),
        "gas_influence_gap",
    )

# 4b. Gas power cost
cost = data.query(
    "SELECT date, srmc_eur_mwh, gas_source FROM gas_cost_daily "
    "WHERE date BETWEEN ? AND ? ORDER BY date",
    [start, end],
)
cost_m = data.query(
    "SELECT month, srmc_eur_mwh FROM gas_cost_monthly "
    "WHERE month BETWEEN date_trunc('month', CAST(? AS DATE)) AND ? ORDER BY month",
    [start, end],
)
if cost.empty:
    st.info("No gas power cost for this period.")
else:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=cost["date"],
            y=cost["srmc_eur_mwh"],
            mode="lines",
            name="Daily",
            line={"width": 2, "color": theme.ORANGE},
            hovertemplate="%{y:,.1f}",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=cost_m["month"],
            y=cost_m["srmc_eur_mwh"],
            mode="lines",
            name="Monthly mean",
            line={"width": 2, "color": theme.INK},
            hovertemplate="%{y:,.1f}",
        )
    )
    fig.update_yaxes(title="€/MWh")
    spans = cost.groupby("gas_source")["date"].agg(["min", "max"])
    wb = spans.loc["worldbank_monthly"] if "worldbank_monthly" in spans.index else None
    eex = spans.loc["eex_ngp"] if "eex_ngp" in spans.index else None
    if wb is not None and eex is not None:
        switch = (
            f" World Bank monthly gas price until {wb['max']:%d %b %Y},"
            f" EEX NGP daily from {eex['min']:%d %b %Y}."
        )
    elif eex is not None:
        switch = " Gas price source: EEX NGP daily."
    elif wb is not None:
        switch = " Gas price source: World Bank monthly average."
    else:
        switch = ""
    charts.show_chart(
        charts.finish(
            fig,
            "Gas power cost, daily and monthly mean",
            "Daily gas power cost (gas / 0.5 + 0.37 x carbon + 2), €/MWh, with monthly mean."
            + switch,
            SOURCE,
        ),
        cost.rename(columns={"srmc_eur_mwh": "gas_power_cost_eur_mwh"}),
        "gas_power_cost_daily",
    )

# 5. Wind + solar bins
st.subheader("Wind and solar")
years = [
    int(y)
    for y in data.query("SELECT DISTINCT year FROM gas_influence_wind_solar ORDER BY year")["year"]
]
if not years:
    st.info("No wind and solar data.")
else:
    ws_year = st.selectbox(
        "Year", years, index=years.index(year) if year in years else len(years) - 1
    )
    ws = data.query(
        f"""
        SELECT area, wind_solar_bin AS bin,
               sum(intervals * influenced_share) / sum(intervals) AS share
        FROM gas_influence_wind_solar
        WHERE year = ? AND area IN ({marks(areas)}) GROUP BY ALL ORDER BY bin
        """,
        [ws_year, *areas],
    )
    if ws.empty:
        st.info("No wind and solar data for this selection.")
    else:
        focus = titles.focus_area(list(ws["area"].unique()))
        edge = (
            ws[ws["area"] == focus].sort_values("bin")["share"] if focus else ws.iloc[:0]["share"]
        )
        ws["bin"] = ws["bin"].apply(lambda b: f"{b:.0%}-{b + 0.1:.0%}")
        name = theme.AREA_LABELS.get(str(focus), str(focus))
        ws_title = titles.compare(
            edge.iloc[-1] if len(edge) > 1 else float("nan"),
            edge.iloc[0] if len(edge) > 1 else float("nan"),
            f"{name}: gas sets the price more often when wind and solar supply more",
            f"{name}: gas sets the price less often when wind and solar supply more",
            "Share of gas-set intervals by wind and solar share of generation",
        )
        fig = charts.bars(
            ws,
            "bin",
            "share",
            "area",
            ws_title,
            f"Share of intervals at or above gas power cost, by wind+solar share of "
            f"generation (deciles), {ws_year}",
            SOURCE,
            "Share of intervals",
            colors=theme.AREA_COLORS,
        )
        fig.update_yaxes(tickformat=".0%")
        fig.update_traces(hovertemplate="%{y:.1%}")
        charts.show_chart(
            fig,
            ws.rename(columns={"bin": "wind_solar_share_bin", "share": "share_of_intervals"}),
            "gas_influence_wind_solar",
        )

# 6. Sensitivity
st.subheader("Sensitivity to assumptions")
sens = data.query(
    f"""
    SELECT scenario, area, sum(intervals * influenced_share) / sum(intervals) AS share
    FROM gas_influence_sensitivity
    WHERE month BETWEEN date_trunc('month', CAST(? AS DATE)) AND ? AND area IN ({marks(areas)})
    GROUP BY ALL ORDER BY scenario, area
    """,
    [start, end, *areas],
)
if sens.empty:
    st.info("No sensitivity data for this selection.")
else:
    wide = sens.pivot_table(index="scenario", columns="area", values="share")
    st.dataframe(wide.rename(columns=label).map(pct), width="stretch")
st.caption(
    "Scenarios: efficiency_45, efficiency_50 (base case) and efficiency_55 change the efficiency "
    "of the reference gas plant; monthly_gas_only uses the World Bank monthly gas price on every "
    "day instead of the EEX daily price."
)

# 7. Explanation
st.subheader("How to read this")
st.markdown(
    "A gas-influenced interval is one where the day-ahead price is at or above the gas power "
    "cost of that day, so a gas plant could plausibly be setting the price. The gas power cost "
    "is gas price / efficiency + carbon intensity x carbon price + 2 €/MWh of variable costs, "
    "at 50% efficiency and 0.37 tCO₂/MWh. Limitations: the TTF gas price is used for every "
    "country, the World Bank monthly gas price replaces the daily price before the EEX "
    "history starts, and the coal condition of the Ember method is not applied."
)

# 8. Benchmarks
benchmarks.panel(["R9a", "R9b"])
