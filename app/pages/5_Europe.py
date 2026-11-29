"""Europe: how Italian prices compare with the neighbouring countries."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
from components import benchmarks, charts, data, filters, theme

from italy_power import config

st.set_page_config(page_title="Europe", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform, EEX, World Bank; author's calculations"
SOURCE_PRICES = "Source: ENTSO-E Transparency Platform; author's calculations"
DEFAULT_NEIGHBOURS = ["ES", "FR", "DE_LU"]
CONTRAST = "ES"
LOCAL = "timezone('Europe/Rome', timestamp)"


def eur(value: float, digits: int = 1) -> str:
    return "n/a" if pd.isna(value) else f"€{value:,.{digits}f}"


def label(area: str) -> str:
    return theme.AREA_LABELS.get(area, area)


def marks(items: list[str]) -> str:
    return ", ".join("?" for _ in items)


def pick_year(years: pd.DataFrame) -> tuple[int, bool]:
    """Latest calendar year ending on 31 December, else the latest year (marked to date)."""
    full = years[years["last"].apply(lambda d: d.month == 12 and d.day == 31)]
    if full.empty:
        return int(years["y"].max()), False
    return int(full["y"].max()), True


st.title("Italy in Europe")
st.markdown(
    "Neighbours are shown in their own market data. Greece is one hour ahead of Italy "
    "(Eastern European Time), so metrics tied to Italian local hours are approximate for "
    "Greece. Spain is the main contrast case for Italy on this page."
)

# Annual averages per area on both bases
annual = data.query(
    f"""
    SELECT area, year({LOCAL}) AS y, max(CAST({LOCAL} AS DATE)) AS "last",
           count(*) AS hours,
           avg(price_eur_mwh) AS simple,
           sum(price_eur_mwh * load_mw) / nullif(sum(load_mw), 0) AS weighted
    FROM prices_hourly
    WHERE price_eur_mwh IS NOT NULL
    GROUP BY area, y
    """
)
if annual.empty or annual[annual["area"] == config.ITALY].empty:
    st.info("No Italian price data available.")
    st.stop()
annual["primary"] = annual["weighted"].where(annual["weighted"].notna(), annual["simple"])
annual["basis"] = annual["weighted"].notna().map({True: "load-weighted", False: "simple mean"})

it_years = annual[annual["area"] == config.ITALY]
both = it_years[it_years["y"].isin(annual[annual["area"] == CONTRAST]["y"])]
year, is_full = pick_year(both if not both.empty else it_years)
year_label = str(year) if is_full else f"{year} to date"
rows = annual[(annual["y"] == year) & annual["area"].isin([config.ITALY, *config.NEIGHBOURS])]
rows = rows.set_index("area")
it_row = rows.loc[config.ITALY]
es_row = rows.loc[CONTRAST] if CONTRAST in rows.index else None

# 1. Headline
more = float("nan")
if es_row is not None and es_row["primary"] > 0:
    more = (it_row["primary"] / es_row["primary"] - 1) * 100
if pd.isna(more):
    st.header(
        f"Italy's average day-ahead price was {eur(it_row['primary'], 0)}/MWh in {year_label}"
    )
else:
    word = "more" if more >= 0 else "less"
    st.header(f"Italy paid {abs(more):.0f}% {word} than Spain in {year_label}")
with_load = [a for a in rows.index if pd.notna(rows.loc[a, "weighted"])]
without_load = [a for a in rows.index if a not in with_load]
subtitle = (
    f"Annual average day-ahead price, {year_label}: Italy {eur(it_row['primary'])}/MWh"
    + (f", Spain {eur(es_row['primary'])}/MWh" if es_row is not None else "")
    + ". Load-weighted averages where the data has load ("
    + (", ".join(label(a) for a in with_load) or "none")
    + "); simple means for areas without load ("
    + (", ".join(label(a) for a in without_load) or "none")
    + ")."
)
if es_row is not None and es_row["simple"] > 0:
    simple_more = (it_row["simple"] / es_row["simple"] - 1) * 100
    subtitle += f" On simple means the difference is {simple_more:+.0f}%."
st.caption(subtitle)

order = {a: i for i, a in enumerate([config.ITALY, *config.NEIGHBOURS])}
table = rows.reset_index()
table["order"] = table["area"].map(order)
table = table.dropna(subset=["order"]).sort_values("order")
st.markdown(f"**Average price by country, {year_label}**")
st.dataframe(
    pd.DataFrame(
        {
            "Country": table["area"].map(label),
            "Load-weighted (EUR/MWh)": table["weighted"].map(eur),
            "Simple mean (EUR/MWh)": table["simple"].map(eur),
            "Headline basis": table["basis"],
            "Hours": table["hours"],
        }
    ),
    hide_index=True,
    width="stretch",
)

# 2. Monthly lines
neighbours_available = [a for a in config.NEIGHBOURS if a in set(annual["area"])]
flt = filters.sidebar(DEFAULT_NEIGHBOURS, allow=neighbours_available)
selected = [a for a in flt.areas if a in neighbours_available]
shown = [config.ITALY, *selected]
st.subheader("Monthly average price")
monthly = data.query(
    f"""
    SELECT area, date_trunc('month', {LOCAL}) AS month,
           avg(price_eur_mwh) AS simple,
           sum(price_eur_mwh * load_mw) / nullif(sum(load_mw), 0) AS weighted
    FROM prices_hourly
    WHERE price_eur_mwh IS NOT NULL
      AND CAST({LOCAL} AS DATE) BETWEEN ? AND ?
      AND area IN ({marks(shown)})
    GROUP BY area, month
    """,
    [flt.start, flt.end, *shown],
)
if monthly.empty:
    st.info("No price data for this selection.")
else:
    monthly["primary"] = monthly["weighted"].where(monthly["weighted"].notna(), monthly["simple"])
    monthly["order"] = monthly["area"].map({a: i for i, a in enumerate(shown)})
    monthly = monthly.sort_values(["order", "month"]).drop(columns="order")
    charts.show_chart(
        charts.line(
            monthly,
            "month",
            "primary",
            "area",
            f"Monthly average day-ahead price, {flt.start:%b %Y} to {flt.end:%b %Y}",
            "Load-weighted where load exists (Italy, Spain), simple mean otherwise; EUR/MWh",
            SOURCE_PRICES,
            "EUR/MWh",
            colors=theme.AREA_COLORS,
        ),
        monthly.rename(
            columns={
                "primary": "price_primary_eur_mwh",
                "weighted": "price_load_weighted_eur_mwh",
                "simple": "price_simple_mean_eur_mwh",
            }
        ),
        "europe_monthly_prices",
    )

# 3. Gas-influenced share
st.subheader("Gas-influenced share of hours")
gas_years = data.query(
    """
    SELECT year(local_date) AS y, max(local_date) AS "last"
    FROM gas_influence_hourly WHERE area = 'IT' GROUP BY y
    """
)
if gas_years.empty:
    st.info("No gas-influence data available.")
else:
    gas_year, gas_full = pick_year(gas_years)
    gas_label = str(gas_year) if gas_full else f"{gas_year} to date"
    countries = [config.ITALY, *config.NEIGHBOURS]
    share = data.query(
        f"""
        SELECT area, avg(CAST(influenced AS DOUBLE)) * 100 AS share, count(*) AS hours
        FROM gas_influence_hourly
        WHERE year(local_date) = ? AND area IN ({marks(countries)})
        GROUP BY area
        """,
        [gas_year, *countries],
    )
    share = share.dropna(subset=["share"]).sort_values("share", ascending=False, kind="stable")
    if share.empty:
        st.info("No gas-influence data for this year.")
    else:
        share["country"] = share["area"].map(label)
        charts.show_chart(
            charts.bars(
                share,
                "country",
                "share",
                "area",
                f"Share of hours priced at or above the gas power cost, {gas_label}",
                "Share of hourly prices at or above the gas power cost of the day, % of hours",
                SOURCE,
                "% of hours",
                colors=theme.AREA_COLORS,
                barmode="overlay",
            ),
            share[["area", "country", "share", "hours"]].rename(
                columns={"share": "share_of_hours_pct"}
            ),
            "europe_gas_influenced_share",
        )
        st.caption(
            "The same daily gas power cost is applied to every country, so the shares are "
            "comparable. The Ember coal condition is not applied."
        )

# 4. Benchmarks
benchmarks.panel(["R7", "R8"])


def benchmark_caption() -> str:
    """Caption comparing Italy's March 2026 simple mean and load-weighted value with Ember's."""
    neutral = (
        "The dashboard shows the load-weighted value as primary and the simple mean alongside; "
        "Ember's monthly averages may be simple means (see methodology)."
    )
    r7 = next((r for r in data.load_replication() if r.get("id") == "R7"), None)
    simple = data.query(
        f"""
        SELECT avg(price_eur_mwh) AS simple FROM prices_hourly
        WHERE area = 'IT' AND price_eur_mwh IS NOT NULL
          AND CAST({LOCAL} AS DATE) BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'
        """
    )["simple"].iloc[0]
    if r7 is None or pd.isna(simple) or r7.get("ember_value") is None:
        return neutral
    weighted = r7.get("our_value")
    if weighted is None:
        return neutral
    return (
        "Ember's monthly averages appear to be simple means of hourly prices: Italy, March 2026, "
        f"simple mean {simple:.1f} against Ember's {r7['ember_value']:g} "
        f"(load-weighted {weighted:.1f}). The dashboard shows the load-weighted value as "
        "primary and the simple mean alongside (see methodology)."
    )


st.caption(benchmark_caption())
