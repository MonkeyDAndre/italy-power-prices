"""Gas influence: how often gas sets the price, by area, month and hour."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components import charts, data, filters, theme, titles

st.set_page_config(page_title="Gas influence", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform, EEX, World Bank; author's calculations"
NAN = float("nan")
ACER_2025 = (
    "https://www.acer.europa.eu/sites/default/files/documents/Publications/"
    "2025_ACER_Gas_Electricity_Key_Developments.pdf"
)
EMBER_COSTS = "https://ember-energy.org/data/european-electricity-prices-and-costs/"
IPCC_2006 = "https://www.ipcc-nggip.iges.or.jp/public/2006gl/vol2.html"
EFFICIENCY_SCENARIOS = {
    "efficiency_45": "Plant efficiency 45% (higher gas power cost)",
    "efficiency_50": "Plant efficiency 50% (base case)",
    "efficiency_55": "Plant efficiency 55% (lower gas power cost)",
}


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
        f"""
        SELECT sum(price_eur_mwh * load_mw)
                 / nullif(sum(load_mw) FILTER (WHERE price_eur_mwh IS NOT NULL), 0) AS weighted,
               avg(price_eur_mwh) AS simple
        FROM prices_hourly WHERE area = ? AND year({data.LOCAL_TIME}) = ?
        """,
        [area, year],
    ).iloc[0]
    weighted, simple = pd.to_numeric(pd.Series([row["weighted"], row["simple"]]), errors="coerce")
    return float(weighted), float(simple)


st.title("Gas influence")
st.caption("How often gas sets the price of power, by country, month and hour.")

last_days = data.query(
    "SELECT year(local_date) AS y, max(local_date) AS last FROM gas_influence_hourly GROUP BY y"
)
if last_days.empty:
    st.info("No gas influence data available.")
    st.stop()

# 1. What we measure
st.subheader("What \u201cgas-influenced\u201d means")
st.markdown(
    "In the day-ahead market every hour clears at the offer of the last, most expensive plant "
    "needed to meet demand. When that plant burns gas, the price of power follows the price of "
    "gas. An hour is **gas-influenced** when its price is at or above the **gas power cost**: "
    "what it costs a typical gas plant to produce one more MWh that day. At that price a gas "
    "plant can be the one setting the price. The share of gas-influenced hours is the measure "
    f"used by the European energy regulator ([ACER, 2025, p. 28]({ACER_2025})) to track how "
    "much power prices depend on gas.\n\n"
    "The gas power cost adds up the gas a plant burns, the CO\u2082 allowances it must buy and "
    "its variable operating costs:\n\n"
    "**gas power cost = gas price / 0.50 + 0.37 tCO\u2082/MWh x carbon price + \u20ac2/MWh**\n\n"
    "for a plant with 50% efficiency. The assumptions, and how much the results depend on them, "
    "are at the end of the page."
)

flt = filters.sidebar()
areas, start, end = flt.areas, flt.start, flt.end
fine = st.sidebar.toggle("15-minute prices (from Oct 2025)", value=False)
table = "gas_influence_15min" if fine else "gas_influence_hourly"
unit_word = "15-minute" if fine else "hourly"
label = {a: theme.AREA_LABELS.get(a, a) for a in areas}

# 2. Gas power cost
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

# 3. Results: headline
full = last_days[last_days["last"].apply(lambda d: d.month == 12 and d.day == 31)]
year = int(full["y"].max()) if not full.empty else int(last_days["y"].max())
year_label = f"{year}" if not full.empty else f"{year} to date"

st.header(f"How often gas set the price in {year_label}")
head_options = data.countries("gas_influence_hourly")
head_areas = st.multiselect(
    "Countries to compare",
    head_options,
    default=[a for a in ("IT", "ES") if a in head_options],
    format_func=lambda a: theme.AREA_LABELS.get(a, a),
    key="head_areas",
)
head = share_for(year, head_areas) if head_areas else pd.DataFrame()
if head.empty:
    st.info("Select at least one country.")
else:
    head = head.sort_values("area", key=lambda c: c.map(head_areas.index)).reset_index(drop=True)
    head["country"] = head["area"].map(lambda a: theme.AREA_LABELS.get(a, a))
    shares = head.set_index("area")["share"]
    others = shares.drop("IT", errors="ignore").dropna()
    if "IT" not in shares:
        head_title = f"Share of gas-influenced hours in {year_label}"
    elif others.empty:
        head_title = f"Gas set the price in Italy in {pct(shares['IT'])} of hours in {year_label}"
    elif len(others) == 1:
        other = theme.AREA_LABELS.get(others.index[0], others.index[0])
        head_title = (
            f"Gas set the price in Italy in {pct(shares['IT'])} of hours in {year_label}, "
            f"against {pct(others.iloc[0])} in {other}"
        )
    else:
        head_title = (
            f"Gas set the price in Italy in {pct(shares['IT'])} of hours in {year_label}, "
            f"against {pct(others.min())} to {pct(others.max())} in the other countries selected"
        )
    prices = [(a, *avg_prices(year, a)) for a in head["area"]]
    head["price_load_weighted_eur_mwh"] = [w for _, w, _ in prices]
    head["price_simple_mean_eur_mwh"] = [s for _, _, s in prices]
    fig = charts.bars(
        head,
        "country",
        "share",
        "area",
        head_title,
        "Share of hours with the day-ahead price at or above the gas power cost",
        SOURCE,
        "Share of hours",
        colors=theme.AREA_COLORS,
    )
    fig.update_yaxes(tickformat=".0%")
    fig.update_traces(hovertemplate="%{y:.1%}")
    fig.update_layout(showlegend=False)
    charts.show_chart(
        fig,
        head[["area", "share", "price_load_weighted_eur_mwh", "price_simple_mean_eur_mwh"]].rename(
            columns={"share": "share_of_hours"}
        ),
        "gas_influence_headline",
    )
    price_text = "; ".join(
        f"{theme.AREA_LABELS.get(a, a)} {eur(w)}"
        if pd.notna(w)
        else f"{theme.AREA_LABELS.get(a, a)} {eur(s)} (simple mean, no load data)"
        for a, w, s in prices
    )
    st.caption(f"Average day-ahead price in {year_label}, load-weighted: {price_text}.")

# 4. Monthly share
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

# 5. Heatmap
st.subheader("When gas sets the price")
hm_area = st.selectbox(
    "Area for the heatmap",
    data.countries(table),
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

# 6. Gap distribution
st.subheader("Distance to the gas power cost")
gap_area = st.selectbox(
    "Area for the gap distribution",
    data.countries("gas_gap_monthly"),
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

# 7. Wind + solar bins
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

# 8. Assumptions and sensitivity
st.subheader("Assumptions and sensitivity")
with st.container(border=True):
    st.markdown(
        "The gas power cost describes a typical combined-cycle gas plant:\n\n"
        "- **Efficiency 50%**, on a higher heating value basis (the basis gas prices are quoted "
        "on): two MWh of gas burned per MWh of electricity, the factor ACER also uses.\n"
        "- **0.37 tCO\u2082 per MWh of electricity**: the CO\u2082 emitted at that efficiency, "
        "about 0.185 t per MWh of gas, in line with the IPCC default emission factor for natural "
        f"gas ([2006 IPCC Guidelines, Vol. 2]({IPCC_2006})).\n"
        "- **\u20ac2/MWh** of variable operation and maintenance costs.\n\n"
        "The carbon intensity and the operating cost are the values used by Ember "
        f"([European electricity prices and costs]({EMBER_COSTS})). Prices: TTF gas (EEX daily "
        "index, and the World Bank monthly average before the daily history starts) and the EEX "
        "auction price of EU emission allowances. The same gas power cost is applied to every "
        "country, so their shares are comparable."
    )
    sens = data.query(
        f"""
        SELECT scenario, area, sum(intervals * influenced_share) / sum(intervals) AS share
        FROM gas_influence_sensitivity
        WHERE month BETWEEN date_trunc('month', CAST(? AS DATE)) AND ?
          AND area IN ({marks(areas)}) AND scenario IN ({marks(list(EFFICIENCY_SCENARIOS))})
        GROUP BY ALL
        """,
        [start, end, *areas, *EFFICIENCY_SCENARIOS],
    )
    if sens.empty:
        st.info("No sensitivity data for this selection.")
    else:
        wide = sens.pivot_table(index="scenario", columns="area", values="share")
        wide = wide.reindex([s for s in EFFICIENCY_SCENARIOS if s in wide.index])
        wide = wide[[a for a in areas if a in wide.columns]]
        it = wide["IT"] if "IT" in wide.columns else None
        if it is not None and it.notna().all() and len(it) == len(EFFICIENCY_SCENARIOS):
            st.markdown(
                f"**With plant efficiency between 45% and 55%, Italy's share of gas-influenced "
                f"hours ranges from {pct(it.min())} to {pct(it.max())}** "
                f"({pct(it['efficiency_50'])} in the base case)."
            )
        else:
            st.markdown("**Share of gas-influenced hours by plant efficiency**")
        base = wide.loc["efficiency_50"] if "efficiency_50" in wide.index else None

        def cell(scenario: str, area: str) -> str:
            value = wide.loc[scenario, area]
            if pd.isna(value):
                return "n/a"
            if base is None or scenario == "efficiency_50" or pd.isna(base[area]):
                return pct(value)
            return f"{pct(value)} ({(value - base[area]) * 100:+.0f} pp)"

        table = pd.DataFrame(
            {label.get(a, a): [cell(s, a) for s in wide.index] for a in wide.columns},
            index=[EFFICIENCY_SCENARIOS[s] for s in wide.index],
        )
        st.dataframe(table, width="stretch")
        st.caption(
            "Share of hourly intervals at or above the gas power cost in the selected period; "
            "in brackets, the difference from the base case in percentage points. A less "
            "efficient plant burns more gas per MWh, so its cost is higher and fewer hours reach "
            "it; a more efficient plant has the opposite effect."
        )
