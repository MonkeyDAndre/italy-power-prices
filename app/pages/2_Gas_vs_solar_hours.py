"""Gas hours vs solar hours: how much cheaper midday solar hours are than evening gas hours."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
from components import benchmarks, charts, data, filters, theme, titles

st.set_page_config(page_title="Gas hours vs solar hours", layout="wide")
SOURCE = "Source: ENTSO-E Transparency Platform; author's calculations"
NAN = float("nan")
WINDOW_LABELS = {"gas_peak": "Gas-peak hours", "solar": "Solar hours", "other": "Other hours"}
MIX_LABELS = {"gas_dependent": "Gas-dependent hours", "solar_rich": "Solar-rich hours"}


def pct(value: float, digits: int = 0) -> str:
    return "n/a" if pd.isna(value) else f"{value:.{digits}%}"


def eur(value: float) -> str:
    return "n/a" if pd.isna(value) else f"€{value:,.1f}/MWh"


def marks(areas: list[str]) -> str:
    return ", ".join("?" for _ in areas)


def window_case(hour: str) -> str:
    return (
        f"CASE WHEN {hour} BETWEEN 7 AND 15 THEN 'solar' "
        f"WHEN {hour} <= 5 OR {hour} BETWEEN 17 AND 22 THEN 'gas_peak' ELSE 'other' END"
    )


def discount(solar: float, gas: float) -> float:
    return NAN if pd.isna(solar) or pd.isna(gas) or gas == 0 else 1 - solar / gas


def window_prices(start: object, end: object, areas: list[str]) -> pd.DataFrame:
    """Load-weighted and simple mean price per area and window from hourly prices."""
    local = "timezone('Europe/Rome', timestamp)"
    return data.query(
        f"""
        SELECT area, {window_case(f"hour({local})")} AS window,
               sum(price_eur_mwh * load_mw) / nullif(sum(load_mw), 0) AS weighted,
               avg(price_eur_mwh) AS simple
        FROM prices_hourly
        WHERE price_eur_mwh IS NOT NULL AND CAST({local} AS DATE) BETWEEN ? AND ?
          AND area IN ({marks(areas)})
        GROUP BY ALL
        """,
        [start, end, *areas],
    )


def interval_means(start: object, end: object, areas: list[str]) -> pd.DataFrame:
    return data.query(
        f"""
        SELECT area, "window", sum(price_eur_mwh * intervals) / sum(intervals) AS price
        FROM hour_windows_monthly
        WHERE price_eur_mwh IS NOT NULL
          AND month BETWEEN date_trunc('month', CAST(? AS DATE)) AND ?
          AND area IN ({marks(areas)})
        GROUP BY ALL
        """,
        [start, end, *areas],
    )


def gap_title(subject: str, solar_label: str, gas_label: str, solar: float, gas: float) -> str:
    """Title stating whether the solar-side price was below or above the gas-side price."""
    neutral = f"{subject}: {solar_label} and {gas_label} prices"
    if pd.isna(solar) or pd.isna(gas) or gas <= 0:
        return neutral
    return titles.compare(
        solar,
        gas,
        f"{subject}: {solar_label} prices were {solar / gas - 1:.0%} above {gas_label} prices",
        f"{subject}: {solar_label} prices were {1 - solar / gas:.0%} below {gas_label} prices",
        neutral,
    )


def solar_discounts(frame: pd.DataFrame, column: str) -> dict[str, float]:
    if frame.empty:
        return {}
    wide = frame.pivot_table(index="area", columns="window", values=column)
    return {
        str(area): discount(wide.loc[area].get("solar", NAN), wide.loc[area].get("gas_peak", NAN))
        for area in wide.index
    }


st.title("Gas hours vs solar hours")
st.caption("Prices in the evening and night gas-peak hours against the midday solar hours.")

months = data.query("SELECT DISTINCT month FROM hour_windows_monthly ORDER BY month")["month"]
if months.empty:
    st.info("No hour window data available.")
    st.stop()
years_present = sorted({int(m.year) for m in months})
full_years = [y for y in years_present if sum(m.year == y for m in months) == 12]
year = max(full_years) if full_years else years_present[-1]
year_label = f"{year}" if year in full_years else f"{year} to date"

y_start, y_end = f"{year}-01-01", f"{year}-12-31"
head_simple = solar_discounts(interval_means(y_start, y_end, ["IT", "ES"]), "price")
head_w = solar_discounts(window_prices(y_start, y_end, ["IT", "ES"]), "weighted")
# Load-weighted is primary (as the bars below); simple mean only where an area has no load data.
head = {
    a: head_w[a] if pd.notna(head_w.get(a, NAN)) else head_simple.get(a, NAN) for a in ("IT", "ES")
}
st.header(
    f"In {year_label}, solar hours were {pct(head['IT'])} cheaper than gas-peak hours "
    f"in Italy, against {pct(head['ES'])} in Spain"
)
st.caption(
    "Discount of solar hours (07-15) against gas-peak hours (00-05 and 17-22), "
    "load-weighted mean price per window. On a simple mean: "
    f"Italy {pct(head_simple.get('IT', NAN))}, Spain {pct(head_simple.get('ES', NAN))}."
)

flt = filters.sidebar(["IT", "ES"])
areas, start, end = flt.areas, flt.start, flt.end

# 2. Average price per window
st.subheader("Average price by hour window")
win = window_prices(start, end, areas)
if win.empty:
    st.info("No price data for this selection.")
else:
    order = list(WINDOW_LABELS)
    win = win.sort_values("window", key=lambda s: s.map(order.index))
    win["label"] = win["window"].map(WINDOW_LABELS)
    focus = titles.focus_area(list(win["area"].unique()))
    by_window = win[win["area"] == focus].set_index("window")["weighted"] if focus else None
    win_title = "Average day-ahead price by hour window"
    if by_window is not None:
        win_title = gap_title(
            theme.AREA_LABELS.get(str(focus), str(focus)),
            "solar-hour",
            "gas-peak",
            by_window.get("solar", NAN),
            by_window.get("gas_peak", NAN),
        )
    charts.show_chart(
        charts.bars(
            win,
            "label",
            "weighted",
            "area",
            win_title,
            "Load-weighted average day-ahead price by hour window, €/MWh",
            SOURCE,
            "€/MWh",
            colors=theme.AREA_COLORS,
        ),
        win.drop(columns="label").rename(
            columns={
                "weighted": "price_load_weighted_eur_mwh",
                "simple": "price_simple_mean_eur_mwh",
            }
        ),
        "gas_vs_solar_window_prices",
    )
    shown = win.pivot_table(index="label", columns="area", values=["weighted", "simple"])
    shown = shown.reindex(list(WINDOW_LABELS.values())).dropna(how="all")
    table = pd.DataFrame(
        {
            f"{theme.AREA_LABELS.get(a, a)} {kind}": shown[col][a].map(eur)
            for a in areas
            if a in shown["weighted"].columns
            for col, kind in (("weighted", "load-weighted"), ("simple", "simple mean"))
        }
    )
    st.dataframe(table, width="stretch")

# 3. Monthly discount
monthly = data.query(
    f"""
    SELECT area, month,
           1 - max(price_eur_mwh) FILTER (WHERE "window" = 'solar')
             / nullif(max(price_eur_mwh) FILTER (WHERE "window" = 'gas_peak'), 0) AS discount
    FROM hour_windows_monthly
    WHERE month BETWEEN date_trunc('month', CAST(? AS DATE)) AND ? AND area IN ({marks(areas)})
    GROUP BY area, month ORDER BY month
    """,
    [start, end, *areas],
).dropna(subset=["discount"])
if monthly.empty:
    st.info("No monthly discount for this selection.")
else:
    charts.show_chart(
        charts.line(
            monthly,
            "month",
            "discount",
            "area",
            "Monthly discount of solar hours against gas-peak hours",
            "Monthly discount of solar-hour price against gas-peak price (1 - solar / gas peak)",
            SOURCE,
            "Discount",
            colors=theme.AREA_COLORS,
            percent=True,
        ),
        monthly.rename(columns={"discount": "discount_share"}),
        "gas_vs_solar_monthly_discount",
    )

# 4. Mix classes
st.subheader("Gas-dependent against solar-rich hours")
mix = data.query(
    f"""
    SELECT area, mix_class, sum(price_eur_mwh * intervals) / sum(intervals) AS price,
           avg(price_eur_mwh) AS simple
    FROM mix_classes_monthly
    WHERE price_eur_mwh IS NOT NULL
      AND month BETWEEN date_trunc('month', CAST(? AS DATE)) AND ? AND area IN ({marks(areas)})
    GROUP BY ALL
    """,
    [start, end, *areas],
)
if mix.empty:
    st.info("No generation-mix data for this selection.")
else:
    mix["label"] = mix["mix_class"].map(MIX_LABELS).fillna(mix["mix_class"])
    mix = mix.sort_values("label")
    mix_focus = titles.focus_area(list(mix["area"].unique()))
    mix_prices = (
        mix[mix["area"] == mix_focus].set_index("mix_class")["price"] if mix_focus else None
    )
    mix_title = "Average price by generation-mix class"
    if mix_prices is not None:
        mix_title = gap_title(
            theme.AREA_LABELS.get(str(mix_focus), str(mix_focus)),
            "solar-rich",
            "gas-dependent",
            mix_prices.get("solar_rich", NAN),
            mix_prices.get("gas_dependent", NAN),
        )
    charts.show_chart(
        charts.bars(
            mix,
            "label",
            "price",
            "area",
            mix_title,
            "Interval-weighted average price by generation-mix class, €/MWh",
            SOURCE,
            "€/MWh",
            colors=theme.AREA_COLORS,
        ),
        mix.drop(columns="label").rename(
            columns={"price": "price_eur_mwh", "simple": "price_simple_mean_eur_mwh"}
        ),
        "gas_vs_solar_mix_classes",
    )
    st.caption(
        "The mix table carries no load, so the primary value weights monthly means by the number "
        "of hourly intervals. Simple mean of the monthly means: "
        + "; ".join(
            f"{theme.AREA_LABELS.get(r.area, r.area)} {r.label.lower()} {eur(r.simple)}"
            for r in mix.itertuples()
        )
        + "."
    )

# 5. Zero or negative prices in solar hours
st.subheader("Zero and negative prices in solar hours")
all_areas = data.available_areas()
zero_areas = st.multiselect(
    "Areas for zero and negative prices",
    all_areas,
    default=[a for a in all_areas if a.startswith("IT_")],
    format_func=lambda a: theme.AREA_LABELS.get(a, a),
)
zero = pd.DataFrame()
if not zero_areas:
    st.info("Select at least one area.")
else:
    zero = data.query(
        f"""
        SELECT area, year(month) AS year, sum(zero_or_negative) AS intervals_at_or_below_zero
        FROM hour_windows_monthly
        WHERE "window" = 'solar' AND month BETWEEN date_trunc('month', CAST(? AS DATE)) AND ?
          AND area IN ({marks(zero_areas)})
        GROUP BY ALL ORDER BY year
        """,
        [start, end, *zero_areas],
    )
    if zero.empty:
        st.info("No zero or negative price data for this selection.")
    else:
        zero["year"] = zero["year"].astype(str)
        fig = charts.bars(
            zero,
            "year",
            "intervals_at_or_below_zero",
            "area",
            "Intervals at or below zero in solar hours, by year and area",
            "Hourly intervals with price at or below zero in solar hours (07-15), by year; "
            "the latest year may be incomplete",
            SOURCE,
            "Intervals",
            colors=theme.AREA_COLORS,
        )
        fig.update_traces(hovertemplate="%{y:,.0f}")
        charts.show_chart(fig, zero, "gas_vs_solar_zero_negative_prices")

# 6. Weekday / weekend
st.subheader("Weekdays and weekends")
split = data.query(
    f"""
    SELECT area, {window_case("local_hour")} AS window, weekend, avg(price_eur_mwh) AS price
    FROM gas_influence_hourly
    WHERE price_eur_mwh IS NOT NULL AND local_date BETWEEN ? AND ? AND area IN ({marks(areas)})
    GROUP BY ALL
    """,
    [start, end, *areas],
)
if split.empty:
    st.info("No weekday and weekend data for this selection.")
else:
    split["day type"] = split["weekend"].map({True: "Weekend", False: "Weekday"})
    split["window"] = split["window"].map(WINDOW_LABELS)
    split["area"] = split["area"].map(lambda a: theme.AREA_LABELS.get(a, a))
    wide = split.pivot_table(index=["area", "window"], columns="day type", values="price")
    st.dataframe(wide.map(eur), width="stretch")
    st.caption("Simple mean of hourly prices; this table carries no load weights.")

# 7. Explanation
st.subheader("How to read this")
st.markdown(
    "The windows are fixed local hours: gas-peak hours are 00-06 and 17-23 (hour-beginning "
    "0-5 and 17-22) and solar hours are 07-16 (hour-beginning 7-15), following the Ember "
    "definition. The other hours are the shoulders. Hours are also classed by the generation "
    "mix: gas-dependent hours have a gas share of generation above 20% and solar-rich hours a "
    "solar share above 20%. The discount is 1 - solar / gas-peak price."
)

# 8. Benchmark
benchmarks.panel(["R3"])
st.caption("This benchmark's source value is under verification (see methodology).")
