"""Overview: what drives Italian electricity prices."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
import streamlit as st
from components import charts, data, theme, titles

st.set_page_config(page_title="Italy's power prices", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform; author's calculations"

KPI_SQL = """
    SELECT
      (SELECT sum(price_eur_mwh * load_mw)
              / nullif(sum(load_mw) FILTER (WHERE price_eur_mwh IS NOT NULL), 0)
         FROM prices_hourly
        WHERE area = 'IT' AND year(timezone('Europe/Rome', timestamp)) = ?) AS price,
      (SELECT avg(price_eur_mwh) FROM prices_hourly
        WHERE area = 'IT' AND year(timezone('Europe/Rome', timestamp)) = ?) AS simple_price,
      (SELECT avg(CAST(influenced AS DOUBLE)) FROM gas_influence_hourly
        WHERE area = 'IT' AND year(local_date) = ?) AS influence,
      (SELECT avg(spread_eur_mwh) FROM daily_spread
        WHERE area = 'IT' AND year(local_date) = ?) AS spread,
      (SELECT sum(battery_mw) / sum(CASE WHEN battery_mw IS NOT NULL THEN load_mw END)
        FROM evening_peak_daily WHERE area = 'IT' AND year(local_date) = ?) AS battery
"""


def kpis(year: int) -> pd.Series:
    return data.query(KPI_SQL, [year] * 5).iloc[0]


def pct(value: float, digits: int = 0) -> str:
    return "n/a" if pd.isna(value) else f"{value:.{digits}%}"


def eur(value: float) -> str:
    return "n/a" if pd.isna(value) else f"€{value:,.0f}/MWh"


def price_title(monthly: pd.DataFrame) -> str:
    """Title comparing Italy and Spain: load-weighted period mean over the months both have."""
    neutral = "Monthly average day-ahead price, Italy and Spain"
    by_area = {a: part.set_index("month") for a, part in monthly.groupby("area")}
    if "IT" not in by_area or "ES" not in by_area:
        return neutral
    common = by_area["IT"].index.intersection(by_area["ES"].index)
    means = {}
    for area in ("IT", "ES"):
        part = by_area[area].loc[common]
        means[area] = (part["price"] * part["load_mw"]).sum() / part["load_mw"].sum()
    it, es = means["IT"], means["ES"]
    if pd.isna(it) or pd.isna(es) or es <= 0:
        return neutral
    gap = abs(it / es - 1)
    word = titles.compare(it, es, "above", "below", "same")
    since = f"since {common.min():%b %Y}"
    if word == "same" or round(gap * 100) == 0:
        return f"Italian power averaged the same as Spain's {since}"
    return f"Italian power averaged {gap:.0%} {word} Spain's {since}"


st.title("Italy's power prices: gas, solar and the evening peak")
st.caption(
    "Personal project, not affiliated with or endorsed by any employer. Uses only public data."
)

latest = data.query("SELECT max(local_date) AS d FROM gas_influence_hourly")["d"].iloc[0]
if pd.isna(latest):
    st.info("No gas influence data available.")
    st.stop()
last_days = data.query(
    "SELECT year(local_date) AS y, max(local_date) AS last FROM gas_influence_hourly GROUP BY y"
)
full = last_days[last_days["last"].apply(lambda d: d.month == 12 and d.day == 31)]
partial_only = full.empty
year = int(latest.year if partial_only else full["y"].max())
ytd_year = int(latest.year) if int(latest.year) > year else None

kpi = kpis(year)
label = f"{year}" if not partial_only else f"{year} to date"

c1, c2, c3, c4 = st.columns(4)
c1.metric(f"Average price {label} (load-weighted)", eur(kpi["price"]))
c2.metric(f"Hours priced at or above gas power cost, {label}", pct(kpi["influence"]))
c3.metric(f"Average daily price spread, {label}", eur(kpi["spread"]))
c4.metric(f"Batteries' share of evening-peak demand, {label}", pct(kpi["battery"], 1))

caption = f"Simple (unweighted) mean of the Italian price {label}: {eur(kpi['simple_price'])}."
if ytd_year is not None:
    ytd = kpis(ytd_year)
    caption += (
        f" Year to date {ytd_year}: price {eur(ytd['price'])}, "
        f"gas-influenced {pct(ytd['influence'])}, spread {eur(ytd['spread'])}, "
        f"batteries {pct(ytd['battery'], 1)}."
    )
st.caption(caption)

monthly = data.query(
    """
    SELECT area, date_trunc('month', timezone('Europe/Rome', timestamp)) AS month,
           sum(price_eur_mwh * load_mw) / nullif(sum(load_mw), 0) AS price,
           sum(load_mw) AS load_mw
    FROM prices_hourly
    WHERE area IN ('IT', 'ES') AND load_mw IS NOT NULL AND price_eur_mwh IS NOT NULL
    GROUP BY ALL ORDER BY month
    """
)
charts.show_chart(
    charts.line(
        monthly,
        "month",
        "price",
        "area",
        price_title(monthly),
        "Monthly average day-ahead price, load-weighted, €/MWh",
        SOURCE,
        "€/MWh",
        colors=theme.AREA_COLORS,
    ),
    monthly.rename(columns={"price": "price_eur_mwh", "load_mw": "load_mwh"}),
    "home_monthly_prices",
)

st.subheader("Explore")
st.markdown(
    "- **Gas influence** — how often gas sets the price, by zone, hour and month\n"
    "- **Gas vs solar hours** — how much solar hours lower prices\n"
    "- **Evening peak** — fossil and battery shares, daily profile, evening ramp\n"
    "- **Daily spread** — value of shifting energy in time, battery arbitrage upper bound\n"
    "- **Europe** — Italy against its neighbours\n"
    "- **Data explorer** — any metric table, with CSV download\n"
    "- **Methodology & quality** — definitions, data checks, replication of published figures"
)
quality = data.load_quality().get("summary", {})
st.caption(
    f"Data up to {latest:%d %b %Y} (Italian local time). Data checks: "
    f"{quality.get('pass', '?')} pass, {quality.get('warn', '?')} warn, "
    f"{quality.get('fail', '?')} fail."
)
