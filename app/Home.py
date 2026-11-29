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

KPI_SQL = f"""
    SELECT
      (SELECT sum(price_eur_mwh * load_mw)
              / nullif(sum(load_mw) FILTER (WHERE price_eur_mwh IS NOT NULL), 0)
         FROM prices_hourly
        WHERE area = 'IT' AND year({data.LOCAL_TIME}) = ?) AS price,
      (SELECT avg(price_eur_mwh) FROM prices_hourly
        WHERE area = 'IT' AND year({data.LOCAL_TIME}) = ?) AS simple_price,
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


def ordinal(n: int) -> str:
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def period_means(monthly: pd.DataFrame) -> tuple[dict[str, float], pd.Index]:
    """Mean price per area over the months all areas have: load-weighted where load exists."""
    by_area = {str(a): part.set_index("month") for a, part in monthly.groupby("area")}
    if not by_area:
        return {}, pd.Index([])
    common = pd.Index(sorted(set.intersection(*(set(p.index) for p in by_area.values()))))
    means = {}
    for area, frame in by_area.items():
        part = frame.loc[common]
        if part["load_mw"].notna().all() and part["load_mw"].sum() > 0:
            means[area] = (part["weighted"] * part["load_mw"]).sum() / part["load_mw"].sum()
        else:
            means[area] = (part["simple"] * part["hours"]).sum() / part["hours"].sum()
    return means, common


def price_title(monthly: pd.DataFrame) -> str:
    """Title comparing Italy with the selected countries over the months they all have."""
    neutral = "Monthly average day-ahead price"
    means, common = period_means(monthly)
    if "IT" not in means or len(means) < 2 or common.empty or pd.isna(means["IT"]):
        return neutral
    since = f"since {common.min():%b %Y}"
    others = {a: v for a, v in means.items() if a != "IT" and pd.notna(v)}
    if len(others) == 1:
        area, other = next(iter(others.items()))
        name = theme.AREA_LABELS.get(area, area)
        it = means["IT"]
        if other <= 0:
            return neutral
        gap = abs(it / other - 1)
        word = titles.compare(it, other, "above", "below", "same")
        if word == "same" or round(gap * 100) == 0:
            return f"Italian power averaged the same as {name}'s {since}"
        return f"Italian power averaged {gap:.0%} {word} {name}'s {since}"
    rank = 1 + sum(v > means["IT"] for v in others.values())
    n = len(others) + 1
    if rank == 1:
        return f"Italian power was the most expensive of the {n} countries selected {since}"
    return (
        f"Italian power was the {ordinal(rank)} most expensive of the {n} countries selected "
        f"{since}"
    )


st.title("Italy's power prices: gas, solar and the evening peak")

latest = data.query("SELECT max(local_date) AS d FROM gas_influence_hourly")["d"].iloc[0]
if pd.isna(latest):
    st.info("No gas influence data available.")
    st.stop()
last_days = data.query(
    "SELECT year(local_date) AS y, max(local_date) AS last FROM gas_influence_hourly GROUP BY y"
)
full = last_days[last_days["last"].apply(lambda d: d.month == 12 and d.day == 31)]
year = int(latest.year)
is_full = year in set(full["y"])
previous = full[full["y"] < year]["y"]
full_year = int(previous.max()) if not previous.empty else None

kpi = kpis(year)
label = f"{year}" if is_full else f"{year} to date"

c1, c2, c3, c4 = st.columns(4)
c1.metric(f"Average price {label} (load-weighted)", eur(kpi["price"]))
c2.metric(f"Hours priced at or above gas power cost, {label}", pct(kpi["influence"]))
c3.metric(f"Average daily price spread, {label}", eur(kpi["spread"]))
c4.metric(f"Batteries' share of evening-peak demand, {label}", pct(kpi["battery"], 1))

caption = f"Simple (unweighted) mean of the Italian price {label}: {eur(kpi['simple_price'])}."
if full_year is not None:
    prev = kpis(full_year)
    caption += (
        f" Full year {full_year}: price {eur(prev['price'])}, "
        f"gas-influenced {pct(prev['influence'])}, spread {eur(prev['spread'])}, "
        f"batteries {pct(prev['battery'], 1)}."
    )
st.caption(caption)

st.subheader("Monthly average price")
price_options = data.countries()
price_areas = st.multiselect(
    "Countries to compare",
    price_options,
    default=[a for a in ("IT", "ES") if a in price_options],
    format_func=lambda a: theme.AREA_LABELS.get(a, a),
    key="home_areas",
)
monthly = pd.DataFrame()
if price_areas:
    monthly = data.query(
        f"""
        SELECT area, date_trunc('month', {data.LOCAL_TIME}) AS month,
               sum(price_eur_mwh * load_mw) FILTER (WHERE load_mw IS NOT NULL)
                 / nullif(sum(load_mw) FILTER (WHERE price_eur_mwh IS NOT NULL), 0) AS weighted,
               avg(price_eur_mwh) AS simple,
               count(price_eur_mwh) AS hours,
               sum(load_mw) FILTER (WHERE price_eur_mwh IS NOT NULL) AS load_mw
        FROM prices_hourly
        WHERE area IN ({", ".join("?" for _ in price_areas)}) AND price_eur_mwh IS NOT NULL
        GROUP BY ALL ORDER BY month
        """,
        list[object](price_areas),
    )
if monthly.empty:
    st.info("Select at least one country.")
else:
    # load-weighted where load exists, simple mean of hourly prices otherwise
    monthly["price"] = monthly["weighted"].where(monthly["weighted"].notna(), monthly["simple"])
    has_load = set(monthly.loc[monthly["weighted"].notna(), "area"])
    order = [a for a in price_areas if a in set(monthly["area"])]
    weighted = [theme.AREA_LABELS.get(a, a) for a in order if a in has_load]
    simple = [theme.AREA_LABELS.get(a, a) for a in order if a not in has_load]
    basis = []
    if weighted:
        basis.append(f"load-weighted for {', '.join(weighted)}")
    if simple:
        basis.append(f"simple mean for {', '.join(simple)} (no load data)")
    charts.show_chart(
        charts.line(
            monthly,
            "month",
            "price",
            "area",
            price_title(monthly),
            "Monthly average day-ahead price, €/MWh; " + "; ".join(basis),
            SOURCE,
            "€/MWh",
            colors=theme.AREA_COLORS,
        ),
        monthly[["area", "month", "price", "weighted", "simple", "load_mw"]].rename(
            columns={
                "price": "price_eur_mwh",
                "weighted": "price_load_weighted_eur_mwh",
                "simple": "price_simple_mean_eur_mwh",
                "load_mw": "load_mwh",
            }
        ),
        "home_monthly_prices",
    )

st.subheader("Explore")
st.markdown(
    "- **Gas influence** — how often gas sets the price, by country, hour and month\n"
    "- **Gas vs solar hours** — how much solar hours lower prices\n"
    "- **Evening peak** — fossil and battery shares, daily profile, evening ramp\n"
    "- **Daily spread** — value of shifting energy in time, battery arbitrage upper bound\n"
    "- **Data explorer** — any metric table, with CSV download\n"
    "- **Methodology & quality** — definitions, data checks, sources"
)
quality = data.load_quality().get("summary", {})
st.caption(
    f"Data up to {latest:%d %b %Y} (Italian local time). Data checks: "
    f"{quality.get('pass', '?')} pass, {quality.get('warn', '?')} warn, "
    f"{quality.get('fail', '?')} fail."
)
