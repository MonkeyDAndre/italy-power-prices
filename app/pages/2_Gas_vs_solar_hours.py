"""Gas hours vs solar hours: how much cheaper midday solar hours are than evening gas hours."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
from components import charts, data, filters, theme, titles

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
    local = data.LOCAL_TIME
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

# 1. What we compare
it_windows = window_prices(y_start, y_end, ["IT"])
it_prices = it_windows.set_index("window")["weighted"] if not it_windows.empty else pd.Series()
it_gas, it_solar = it_prices.get("gas_peak", NAN), it_prices.get("solar", NAN)
st.subheader("What we compare")
example = ""
if pd.notna(it_gas) and pd.notna(it_solar):
    example = (
        f" For example, in {year_label} Italian power cost on average {eur(it_gas)} in gas-peak "
        f"hours and {eur(it_solar)} in solar hours, so the discount was 1 - "
        f"{it_solar:,.1f} / {it_gas:,.1f} = {pct(discount(it_solar, it_gas))}."
    )
st.markdown(
    "Every day is split into fixed windows of local time, each country on its own clock:\n\n"
    "- **Solar hours**, 07:00-16:00: when solar panels produce most of their output.\n"
    "- **Gas-peak hours**, 00:00-06:00 and 17:00-23:00: night and evening, when there is no "
    "solar output and gas plants are needed most.\n"
    "- **Other hours**, 06:00-07:00, 16:00-17:00 and 23:00-24:00: the transitions.\n\n"
    "The **discount of solar "
    "hours** is how much cheaper power is in solar hours than in gas-peak hours, as a share of "
    "the gas-peak price:\n\n"
    "**discount = 1 - average price in solar hours / average price in gas-peak hours**"
    "\n\n"
    f"{example.strip()}\n\n"
    "A larger discount means solar is pushing midday prices further below the gas-driven "
    "evening prices: more value in moving consumption to midday, or in storing cheap midday "
    "power for the evening. A discount near zero means solar hours are priced almost like gas "
    "hours; a negative discount means they were more expensive. Averages are load-weighted "
    "where load data exist and simple means elsewhere."
)
# 2. Headline
st.header(f"How much cheaper solar hours were in {year_label}")
head_options = data.countries()
head_areas = st.multiselect(
    "Countries to compare",
    head_options,
    default=[a for a in ("IT", "ES") if a in head_options],
    format_func=lambda a: theme.AREA_LABELS.get(a, a),
    key="head_areas",
)
head_simple = (
    solar_discounts(interval_means(y_start, y_end, head_areas), "price") if head_areas else {}
)
head_w = (
    solar_discounts(window_prices(y_start, y_end, head_areas), "weighted") if head_areas else {}
)
# Load-weighted is primary (as the bars below); simple mean only where an area has no load data.
head = pd.DataFrame(
    {
        "area": head_areas,
        "discount_load_weighted": [head_w.get(a, NAN) for a in head_areas],
        "discount_simple_mean": [head_simple.get(a, NAN) for a in head_areas],
    }
)
head["discount"] = head["discount_load_weighted"].where(
    head["discount_load_weighted"].notna(), head["discount_simple_mean"]
)
head = head.dropna(subset=["discount"])
if head.empty:
    st.info("Select at least one country with data.")
else:
    head["country"] = head["area"].map(lambda a: theme.AREA_LABELS.get(a, a))
    disc = head.set_index("area")["discount"]
    others = disc.drop("IT", errors="ignore")
    if "IT" not in disc:
        head_title = f"Discount of solar hours against gas-peak hours in {year_label}"
    else:
        head_title = f"In {year_label}, the solar-hour discount was {pct(disc['IT'])} in Italy"
        if len(others) == 1:
            other = theme.AREA_LABELS.get(others.index[0], others.index[0])
            head_title += f", against {pct(others.iloc[0])} in {other}"
        elif len(others) > 1:
            head_title += (
                f", against {pct(others.min())} to {pct(others.max())} in the other countries "
                "selected"
            )
    weighted = [
        theme.AREA_LABELS.get(a, a)
        for a in head.loc[head["discount_load_weighted"].notna(), "area"]
    ]
    simple = [
        theme.AREA_LABELS.get(a, a) for a in head.loc[head["discount_load_weighted"].isna(), "area"]
    ]
    basis = []
    if weighted:
        basis.append(f"load-weighted for {', '.join(weighted)}")
    if simple:
        basis.append(f"simple mean for {', '.join(simple)} (no load data)")
    fig = charts.bars(
        head,
        "country",
        "discount",
        "area",
        head_title,
        "Discount of solar hours against gas-peak hours (1 - solar / gas-peak price), "
        + "; ".join(basis),
        SOURCE,
        "Discount",
        colors=theme.AREA_COLORS,
    )
    fig.update_yaxes(tickformat=".0%")
    fig.update_traces(hovertemplate="%{y:.1%}")
    fig.update_layout(showlegend=False)
    charts.show_chart(
        fig,
        head[["area", "discount", "discount_load_weighted", "discount_simple_mean"]].rename(
            columns={
                "discount": "discount_share",
                "discount_load_weighted": "discount_load_weighted_share",
                "discount_simple_mean": "discount_simple_mean_share",
            }
        ),
        "gas_vs_solar_headline",
    )
    simple_text = ", ".join(
        f"{theme.AREA_LABELS.get(a, a)} {pct(s)}"
        for a, s in zip(head["area"], head["discount_simple_mean"], strict=True)
    )
    st.caption(f"On a simple mean of hourly prices: {simple_text}.")

flt = filters.sidebar()
areas, start, end = flt.areas, flt.start, flt.end

# 3. Average price per window
st.subheader("Average price by hour window")
win = window_prices(start, end, areas)
if win.empty:
    st.info("No price data for this selection.")
else:
    order = list(WINDOW_LABELS)
    win = win.sort_values("window", key=lambda s: s.map(order.index))
    win["label"] = win["window"].map(WINDOW_LABELS)
    # load-weighted where the area has load, simple mean elsewhere
    win["price"] = win["weighted"].where(win["weighted"].notna(), win["simple"])
    weighted_areas = sorted(set(win.loc[win["weighted"].notna(), "area"]), key=areas.index)
    simple_areas = [a for a in areas if a in set(win["area"]) and a not in weighted_areas]
    focus = titles.focus_area(list(win["area"].unique()))
    by_window = win[win["area"] == focus].set_index("window")["price"] if focus else None
    win_title = "Average day-ahead price by hour window"
    if by_window is not None:
        win_title = gap_title(
            theme.AREA_LABELS.get(str(focus), str(focus)),
            "solar-hour",
            "gas-peak",
            by_window.get("solar", NAN),
            by_window.get("gas_peak", NAN),
        )
    names = lambda items: ", ".join(theme.AREA_LABELS.get(a, a) for a in items)  # noqa: E731
    basis = []
    if weighted_areas:
        basis.append(f"load-weighted for {names(weighted_areas)}")
    if simple_areas:
        basis.append(f"simple mean for {names(simple_areas)} (no load data)")
    charts.show_chart(
        charts.bars(
            win,
            "label",
            "price",
            "area",
            win_title,
            "Average day-ahead price by hour window, €/MWh: " + "; ".join(basis),
            SOURCE,
            "€/MWh",
            colors=theme.AREA_COLORS,
        ),
        win.drop(columns=["label", "price"]).rename(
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

# 4. Monthly discount
st.subheader("Discount month by month")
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
    st.caption(
        "Each point compares the average price of solar hours with that of gas-peak hours in "
        "the same month. The discount is usually larger in spring and summer, when solar output "
        "is high, and shrinks in winter; below zero, solar hours were more expensive."
    )

# 5. Mix classes
st.subheader("Gas-dependent against solar-rich hours")
st.markdown(
    "Fixed windows ignore the weather: a cloudy noon still counts as a solar hour. Here hours "
    "are classed by what actually generated the power: **solar-rich** hours have a solar share "
    "of generation above 20%, **gas-dependent** hours a gas share above 20%. An hour can be "
    "both, or neither."
)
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
mix_missing = [a for a in areas if a not in set(mix["area"])]
if mix.empty:
    st.info("No generation-mix data for this selection.")
else:
    if mix_missing:
        st.caption(
            "No generation data for this period; not shown: "
            + ", ".join(theme.AREA_LABELS.get(a, a) for a in mix_missing)
            + "."
        )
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

# 6. Zero or negative prices in solar hours
st.subheader("Zero and negative prices in solar hours")
zero_areas = areas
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

# 7. Weekday / weekend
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
st.markdown(
    "On weekends demand is lower while solar output is the same, so solar covers a larger part "
    "of midday demand and can push midday prices further down. The chart compares the discount "
    "of solar hours on weekdays (Monday-Friday) and on weekends (Saturday-Sunday)."
)
if split.empty:
    st.info("No weekday and weekend data for this selection.")
else:
    split["day_type"] = split["weekend"].map({True: "Weekend", False: "Weekday"})
    prices = split.pivot_table(index=["area", "day_type"], columns="window", values="price")
    prices = prices.reset_index()
    prices["discount"] = [
        discount(r.get("solar", NAN), r.get("gas_peak", NAN)) for _, r in prices.iterrows()
    ]
    prices = prices.dropna(subset=["discount"])
    if prices.empty:
        st.info("No weekday and weekend discount for this selection.")
    else:
        it = prices[prices["area"] == "IT"].set_index("day_type")["discount"]
        week_title = "Discount of solar hours on weekdays and weekends"
        if {"Weekday", "Weekend"} <= set(it.index):
            week_title = (
                f"Italy: solar hours were {pct(it['Weekend'])} cheaper than gas-peak hours on "
                f"weekends, {pct(it['Weekday'])} on weekdays"
            )
        prices["country"] = prices["area"].map(lambda a: theme.AREA_LABELS.get(a, a))
        ordered = prices.sort_values(
            "area", key=lambda s: s.map(lambda a: areas.index(a) if a in areas else len(areas))
        )
        fig = charts.bars(
            ordered,
            "country",
            "discount",
            "day_type",
            week_title,
            "Discount of solar hours against gas-peak hours (1 - solar / gas-peak price), "
            "simple mean of hourly prices",
            SOURCE,
            "Discount",
            colors={"Weekday": theme.BLUE, "Weekend": theme.ORANGE},
        )
        fig.update_yaxes(tickformat=".0%")
        fig.update_traces(hovertemplate="%{y:.1%}")
        table = ordered.rename(
            columns={
                "gas_peak": "gas_peak_price_eur_mwh",
                "solar": "solar_price_eur_mwh",
                "other": "other_price_eur_mwh",
                "discount": "discount_share",
            }
        ).drop(columns=["country"])
        charts.show_chart(fig, table, "gas_vs_solar_weekday_weekend")
