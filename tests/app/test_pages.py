import base64
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from italy_power import paths, storage

APP = Path(__file__).resolve().parents[2] / "app"


def _extra_tables() -> None:
    folder = paths.processed_dir() / "metrics"
    days = pd.date_range("2026-03-02", periods=2, freq="D")
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": days,
                "month": pd.Timestamp("2026-03-01"),
                "hours": 24,
                "spread_eur_mwh": [40.0, 50.0],
                "arbitrage_2h_eur_mw": [10.0, 20.0],
                "arbitrage_4h_eur_mw": [15.0, 30.0],
                "solar_share_daily": [0.2, 0.3],
            }
        ),
        folder / "daily_spread.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": days,
                "month": pd.Timestamp("2026-03-01"),
                "load_mw": [30000.0, 31000.0],
                "fossil_mw": [15000.0, 15500.0],
                "battery_mw": [900.0, 1000.0],
            }
        ),
        folder / "evening_peak_daily.parquet",
    )


def test_home_renders(metrics_fixture) -> None:
    _extra_tables()
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    assert len(at.metric) == 4


def _year_tables(battery: float | None) -> None:
    """One noon sample per day: all of 2025 plus 3 days of 2026, for IT and ES."""
    folder = paths.processed_dir() / "metrics"
    days = pd.date_range("2025-01-01", "2026-01-03", freq="D")
    ts = pd.date_range("2025-01-01 12:00", periods=len(days), freq="D", tz="UTC")
    is_2025 = days.year == 2025
    price = pd.Series(1.0, index=days).where(is_2025, 3.0)
    price = price.where(~((days.month == 1) & (days.day == 1) & is_2025), 4.0)
    rows = []
    for area, mult in (("IT", 100.0), ("ES", 40.0)):
        rows.append(
            pd.DataFrame(
                {
                    "area": area,
                    "timestamp": ts,
                    "price_eur_mwh": price.to_numpy() * mult,
                    "load_mw": 1000.0,
                }
            )
        )
    hourly = pd.concat(rows, ignore_index=True)
    storage.write_parquet(hourly, folder / "prices_hourly.parquet")
    it = days.to_series().reset_index(drop=True)
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": it,
                "influenced": (it.dt.year == 2025).to_numpy(),
            }
        ),
        folder / "gas_influence_hourly.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": it,
                "spread_eur_mwh": [50.0 if y == 2025 else 70.0 for y in it.dt.year],
            }
        ),
        folder / "daily_spread.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": it,
                "load_mw": 1000.0,
                "battery_mw": battery,
            }
        ).astype({"battery_mw": "float64"}),
        folder / "evening_peak_daily.parquet",
    )


def _table_with(at: AppTest, column: str) -> pd.DataFrame:
    """The page-level table showing `column` (chart data tables sit in expanders too)."""
    return next(d.value for d in at.dataframe if column in d.value.columns)


def _captions(at: AppTest) -> str:
    return " | ".join(c.value for c in at.caption)


def test_home_full_year_tiles_and_ytd_caption(metrics_fixture) -> None:
    _year_tables(battery=20.0)
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    assert len(at.metric) == 4
    labels = [m.label for m in at.metric]
    assert all("2025" in label and "to date" not in label for label in labels)
    values = [m.value for m in at.metric]
    assert values[1] == "100%"
    assert "50" in values[2]
    assert values[3] == "2.0%"
    # load weights are equal, so weighted == simple: (364 * 100 + 400) / 365
    caps = _captions(at)
    assert "Simple (unweighted) mean of the Italian price 2025: €101/MWh" in caps
    assert "€101/MWh" in values[0]
    assert "Year to date 2026: price €300/MWh" in caps
    assert "gas-influenced 0%" in caps
    assert "spread €70/MWh" in caps
    assert "batteries 2.0%" in caps


def test_home_battery_na_when_no_battery_data(metrics_fixture) -> None:
    _year_tables(battery=None)
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    assert [m.value for m in at.metric][3] == "n/a"
    assert "batteries n/a" in _captions(at)


def _gas_tables() -> None:
    folder = paths.processed_dir() / "metrics"
    month = pd.Timestamp("2026-03-01")
    hourly = pd.read_parquet(folder / "gas_influence_hourly.parquet")
    storage.write_parquet(hourly.iloc[:0], folder / "gas_influence_15min.parquet")
    areas = ["IT", "ES"]
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": areas,
                "year": 2026,
                "wind_solar_bin": 0.0,
                "intervals": 10,
                "influenced_share": [0.6, 0.1],
            }
        ),
        folder / "gas_influence_wind_solar.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {
                "scenario": "efficiency_50",
                "area": areas,
                "month": month,
                "intervals": 48,
                "influenced_share": [0.5, 0.0],
            }
        ),
        folder / "gas_influence_sensitivity.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": areas,
                "month": month,
                "intervals": 48,
                "q10": -10.0,
                "q25": -5.0,
                "q50": 0.0,
                "q75": 5.0,
                "q90": 10.0,
            }
        ),
        folder / "gas_gap_monthly.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {
                "date": pd.date_range("2026-03-02", periods=2, freq="D"),
                "srmc_eur_mwh": 110.0,
                "gas_source": "eex_ngp",
            }
        ),
        folder / "gas_cost_daily.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {"month": [month], "srmc_eur_mwh": [110.0], "gas_source": "eex_ngp", "days": 2}
        ),
        folder / "gas_cost_monthly.parquet",
    )


def test_gas_influence_page_renders_headline(metrics_fixture) -> None:
    _gas_tables()
    at = AppTest.from_file(str(APP / "pages" / "1_Gas_influence.py"), default_timeout=60).run()
    assert not at.exception
    # IT: price 100 + hour of day vs gas cost 110 -> hours 10..23 influenced (14 of 24)
    headers = [h.value for h in at.header]
    assert (
        "Gas sets the bar in Italy in 58% of hours in 2026 to date, against 0% in Spain" in headers
    )
    assert len(at.get("plotly_chart")) >= 4


def _page() -> AppTest:
    return AppTest.from_file(str(APP / "pages" / "1_Gas_influence.py"), default_timeout=60)


def test_gas_influence_empty_hourly_table_shows_info(metrics_fixture) -> None:
    _gas_tables()
    folder = paths.processed_dir() / "metrics"
    hourly = pd.read_parquet(folder / "gas_influence_hourly.parquet")
    storage.write_parquet(hourly.iloc[:0], folder / "gas_influence_hourly.parquet")
    at = _page().run()
    assert not at.exception
    assert any("No gas influence data" in i.value for i in at.info)


def test_gas_influence_wind_solar_without_headline_year(metrics_fixture) -> None:
    _gas_tables()
    folder = paths.processed_dir() / "metrics"
    ws = pd.read_parquet(folder / "gas_influence_wind_solar.parquet").assign(year=2024)
    storage.write_parquet(ws, folder / "gas_influence_wind_solar.parquet")
    at = _page().run()
    assert not at.exception
    assert len(at.get("plotly_chart")) >= 4


def test_gas_cost_subtitle_names_worldbank_source(metrics_fixture) -> None:
    _gas_tables()
    folder = paths.processed_dir() / "metrics"
    cost = pd.read_parquet(folder / "gas_cost_daily.parquet").assign(gas_source="worldbank_monthly")
    storage.write_parquet(cost, folder / "gas_cost_daily.parquet")
    at = _page().run()
    assert not at.exception
    titles = " ".join(str(c.proto.spec) for c in at.get("plotly_chart"))
    assert "World Bank monthly average" in titles


def _window_tables() -> None:
    folder = paths.processed_dir() / "metrics"
    month = pd.Timestamp("2026-03-01")
    rows = []
    for area, solar in (("IT", 60.0), ("ES", 80.0), ("IT_SUD", 50.0)):
        for window, price, zero in (
            ("gas_peak", 100.0, 0),
            ("solar", solar, 5),
            ("other", 90.0, 0),
        ):
            rows.append(
                {
                    "area": area,
                    "month": month,
                    "window": window,
                    "intervals": 100,
                    "price_eur_mwh": price,
                    "zero_or_negative": zero,
                }
            )
    storage.write_parquet(pd.DataFrame(rows), folder / "hour_windows_monthly.parquet")
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": ["IT", "IT", "ES", "ES"],
                "month": month,
                "mix_class": ["gas_dependent", "solar_rich"] * 2,
                "intervals": 10,
                "price_eur_mwh": [100.0, 50.0, 90.0, 40.0],
            }
        ),
        folder / "mix_classes_monthly.parquet",
    )


def _solar_page() -> AppTest:
    return AppTest.from_file(str(APP / "pages" / "2_Gas_vs_solar_hours.py"), default_timeout=60)


def test_gas_vs_solar_page_renders_computed_headline(metrics_fixture) -> None:
    _window_tables()
    _load_weighted_prices()
    folder = paths.processed_dir() / "metrics"
    prices = pd.read_parquet(folder / "prices_hourly.parquet")
    local = pd.to_datetime(["2026-03-02 10:00", "2026-03-02 11:00", "2026-03-02 19:00"])
    spain = pd.DataFrame(
        {
            "area": "ES",
            "timestamp": local.tz_localize("Europe/Rome").tz_convert("UTC"),
            "price_eur_mwh": [80.0, 80.0, 100.0],
            "load_mw": 1000.0,
        }
    )
    storage.write_parquet(pd.concat([prices, spain]), folder / "prices_hourly.parquet")
    at = _solar_page().run()
    assert not at.exception
    headers = [h.value for h in at.header]
    # load-weighted: Italy 1 - 85/125 = 32%, Spain 1 - 80/100 = 20%; simple means 40% and 20%
    assert (
        "In 2026 to date, solar hours were 32% cheaper than gas-peak hours in Italy, "
        "against 20% in Spain" in headers
    )
    assert "simple mean: Italy 40%, Spain 20%" in _captions(at)
    assert len(at.get("plotly_chart")) >= 3


def test_gas_vs_solar_page_empty_table_shows_info(metrics_fixture) -> None:
    _window_tables()
    folder = paths.processed_dir() / "metrics"
    windows = pd.read_parquet(folder / "hour_windows_monthly.parquet")
    storage.write_parquet(windows.iloc[:0], folder / "hour_windows_monthly.parquet")
    at = _solar_page().run()
    assert not at.exception
    assert any("No hour window data" in i.value for i in at.info)


def test_gas_vs_solar_page_nan_prices_show_na(metrics_fixture) -> None:
    _window_tables()
    folder = paths.processed_dir() / "metrics"
    windows = pd.read_parquet(folder / "hour_windows_monthly.parquet")
    windows.loc[windows["window"] == "solar", "price_eur_mwh"] = float("nan")
    storage.write_parquet(windows, folder / "hour_windows_monthly.parquet")
    prices = pd.read_parquet(folder / "prices_hourly.parquet")
    prices["price_eur_mwh"] = float("nan")
    storage.write_parquet(prices, folder / "prices_hourly.parquet")
    at = _solar_page().run()
    assert not at.exception
    assert any("n/a cheaper" in h.value for h in at.header)


def _load_weighted_prices() -> None:
    """Unequal loads: solar IT 85 load-weighted vs 70 simple; gas peak 125 vs 150."""
    folder = paths.processed_dir() / "metrics"
    local = pd.to_datetime(
        ["2026-03-02 10:00", "2026-03-02 11:00", "2026-03-02 19:00", "2026-03-02 20:00"]
    )
    ts = local.tz_localize("Europe/Rome").tz_convert("UTC")
    frame = pd.DataFrame(
        {
            "area": "IT",
            "timestamp": ts,
            "price_eur_mwh": [100.0, 40.0, 200.0, 100.0],
            "load_mw": [3000.0, 1000.0, 1000.0, 3000.0],
        }
    )
    zone = frame.iloc[:1].assign(area="IT_SUD")
    storage.write_parquet(pd.concat([frame, zone]), folder / "prices_hourly.parquet")


def test_gas_vs_solar_load_weighted_values_zero_and_weekend(metrics_fixture) -> None:
    _window_tables()
    _load_weighted_prices()
    folder = paths.processed_dir() / "metrics"
    flags = pd.read_parquet(folder / "gas_influence_hourly.parquet")
    weekend = flags["local_date"] == pd.Timestamp("2026-03-03")
    flags["weekend"] = weekend
    flags.loc[weekend, "price_eur_mwh"] += 10.0
    storage.write_parquet(flags, folder / "gas_influence_hourly.parquet")
    at = _solar_page().run()
    assert not at.exception
    # headline is load-weighted, 1 - 85/125 = 32%; the simple-mean caption stays 40%
    assert any("solar hours were 32% cheaper" in h.value for h in at.header)
    assert "simple mean: Italy 40%" in _captions(at)
    window_table = _table_with(at, "Italy load-weighted")
    assert window_table.loc["Solar hours", "Italy load-weighted"] == "€85.0/MWh"
    assert window_table.loc["Solar hours", "Italy simple mean"] == "€70.0/MWh"
    assert window_table.loc["Gas-peak hours", "Italy load-weighted"] == "€125.0/MWh"
    assert window_table.loc["Gas-peak hours", "Italy simple mean"] == "€150.0/MWh"
    # zero/negative: IT_SUD has 5 solar-hour intervals in 2026 in the synthetic table
    zero_chart = at.get("plotly_chart")[-1].proto.spec
    assert "at or below zero" in zero_chart.lower()
    assert "AAAAAAAAFEA=" in zero_chart  # float64 5.0, one bar for IT_SUD 2026
    # weekday/weekend: Italy solar hours 107..115 weekday (mean 111), weekend +10
    split = at.dataframe[len(at.dataframe) - 1].value
    row = split.loc[("Italy", "Solar hours")]
    assert row["Weekday"] == "€111.0/MWh"
    assert row["Weekend"] == "€121.0/MWh"


def _evening_tables(battery_in_march: bool = True) -> None:
    """IT evening data: Feb has no battery data; Mar has load 2000, fossil 1000, battery 200."""
    folder = paths.processed_dir() / "metrics"
    days = pd.date_range("2026-02-01", "2026-03-31", freq="D")
    feb = days.month == 2
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": days,
                "month": days.to_period("M").to_timestamp(),
                "load_mw": [1000.0 if f else 2000.0 for f in feb],
                "fossil_mw": [400.0 if f else 1000.0 for f in feb],
                "battery_mw": [float("nan") if f or not battery_in_march else 200.0 for f in feb],
            }
        ),
        folder / "evening_peak_daily.parquet",
    )
    hours = list(range(24))
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "year": 2026,
                "season": "winter",
                "local_hour": hours,
                "load_mw": 30000.0,
                "solar_mw": [0.0] * 6 + [5000.0] * 12 + [0.0] * 6,
                "wind_mw": 1000.0,
                "gas_mw": 8000.0,
                "fossil_mw": 9000.0,
                "battery_mw": 100.0 if battery_in_march else float("nan"),
                "battery_charge_mw": 50.0,
            }
        ),
        folder / "daily_profile_seasonal.parquet",
    )
    storage.write_parquet(
        pd.DataFrame(
            {
                "area": "IT",
                "local_date": days[:4],
                "trough_mw": 10000.0,
                "peak_mw": [16000.0, 17000.0, 18000.0, 19000.0],
                "ramp_mw_per_hour": [1000.0, 1000.0, 2000.0, 3000.0],
            }
        ),
        folder / "evening_ramp_daily.parquet",
    )


def _evening_page() -> AppTest:
    return AppTest.from_file(str(APP / "pages" / "3_Evening_peak.py"), default_timeout=60)


def _decode(values: object) -> list[float]:
    """Plotly specs encode numeric arrays as {dtype, bdata}; decode them to floats."""
    if isinstance(values, dict):
        raw = base64.b64decode(values["bdata"])
        return [float(v) for v in np.frombuffer(raw, dtype=np.dtype(values["dtype"]))]
    return [float(v) for v in values]


def _chart_values(at: AppTest) -> list[tuple[str, list[float]]]:
    out = []
    for chart in at.get("plotly_chart"):
        for trace in json.loads(chart.proto.spec)["data"]:
            out.append((str(trace["name"]), _decode(trace["y"])))
    return out


def test_evening_peak_headline_and_chart_values(metrics_fixture) -> None:
    _evening_tables()
    at = _evening_page().run()
    assert not at.exception
    # fossil: (28*400 + 31*1000) / (28*1000 + 31*2000) = 46.9%; battery only over March: 10.0%
    assert (
        "Batteries met 10.0% of Italy's evening-peak demand in H1 2026 to date, "
        "fossil plants 47%" in [h.value for h in at.header]
    )
    values = _chart_values(at)
    # the sidebar period (fixture prices span 2-3 March) selects March: charts 1 and 2 are battery
    # and fossil share for that month, while the headline covers the whole half-year
    assert values[0] == ("Italy", [pytest.approx(0.1)])
    assert values[1] == ("Italy", [pytest.approx(0.5)])
    names = [n for n, _ in values]
    assert "Battery discharge" in names
    battery = dict(values)["Battery discharge"]
    assert battery == [100.0] * 24
    # ramp: mean of four February days (1000, 1000, 2000, 3000)
    assert values[-1] == ("2026", [pytest.approx(1750.0)])


def test_evening_peak_battery_na_without_data(metrics_fixture) -> None:
    _evening_tables(battery_in_march=False)
    at = _evening_page().run()
    assert not at.exception
    assert any("Batteries met n/a of Italy's" in h.value for h in at.header)
    assert any("No battery data" in i.value for i in at.info)
    assert any("Battery discharge is not reported" in c.value for c in at.caption)
    assert len(at.get("plotly_chart")) >= 2


def test_evening_peak_empty_table_shows_info(metrics_fixture) -> None:
    _evening_tables()
    folder = paths.processed_dir() / "metrics"
    daily = pd.read_parquet(folder / "evening_peak_daily.parquet")
    storage.write_parquet(daily.iloc[:0], folder / "evening_peak_daily.parquet")
    at = _evening_page().run()
    assert not at.exception
    assert any("No evening peak data" in i.value for i in at.info)


def _spread_tables() -> None:
    """Italy 2025 mean 30, 2026 mean 40 (Jan outlier outside the Mar 2-5 window); Sicily 110."""
    folder = paths.processed_dir() / "metrics"
    hourly = pd.read_parquet(folder / "gas_influence_hourly.parquet")
    extra = [hourly.assign(local_date=hourly["local_date"] + pd.DateOffset(days=d)) for d in (1, 2)]
    storage.write_parquet(
        pd.concat([hourly, *extra], ignore_index=True), folder / "gas_influence_hourly.parquet"
    )
    march = pd.date_range("2026-03-02", periods=4, freq="D")

    def frame(area: str, days: pd.DatetimeIndex, cols: tuple) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "area": area,
                "local_date": days,
                "month": days.to_period("M").to_timestamp(),
                "hours": 24,
                "spread_eur_mwh": cols[0],
                "arbitrage_2h_eur_mw": cols[1],
                "arbitrage_4h_eur_mw": cols[2],
                "solar_share_daily": cols[3],
            }
        )

    rows = [
        frame(
            "IT",
            march,
            (
                [10.0, 20.0, 30.0, 50.0],
                [10.0, -5.0, 20.0, 5.0],
                [15.0, -2.0, 30.0, 10.0],
                [0.1, 0.2, 0.3, 0.4],
            ),
        ),
        frame("IT", pd.DatetimeIndex(["2026-01-10"]), ([90.0], [1.0], [1.0], [0.1])),
        frame(
            "IT",
            pd.DatetimeIndex(["2025-12-01", "2025-12-02"]),
            ([20.0, 40.0], [1.0] * 2, [1.0] * 2, [0.1, 0.1]),
        ),
        frame("IT_SICI", march, ([100.0, 120.0, 100.0, 120.0], [1.0] * 4, [1.0] * 4, [0.3] * 4)),
        frame("IT_NORD", march, ([10.0] * 4, [1.0] * 4, [1.0] * 4, [0.2] * 4)),
    ]
    storage.write_parquet(pd.concat(rows, ignore_index=True), folder / "daily_spread.parquet")


def _spread_page() -> AppTest:
    return AppTest.from_file(str(APP / "pages" / "4_Daily_spread.py"), default_timeout=60)


def test_daily_spread_headline_and_chart_values(metrics_fixture) -> None:
    _spread_tables()
    at = _spread_page().run()
    assert not at.exception
    assert "Italy's daily price spread rose to €40/MWh in 2026; Sicily reached €110" in [
        h.value for h in at.header
    ]
    charts_ = at.get("plotly_chart")
    assert len(charts_) == 5  # monthly line, box, scatter, 2 h bars, 4 h bars
    values = [
        [(str(t["name"]), _decode(t["y"])) for t in json.loads(c.proto.spec)["data"]]
        for c in charts_
    ]
    assert values[0][0] == ("Italy", [pytest.approx(27.5)])
    assert values[1][0] == ("Italy", [10.0, 20.0, 30.0, 50.0])
    spec = json.loads(charts_[2].proto.spec)
    assert "correlation 0.98" in spec["layout"]["title"]["text"]
    assert values[2][1][0] == "Least-squares line"
    assert values[3][0] == ("Italy", [pytest.approx(35.0)])  # positive 2 h days only
    assert values[4][0] == ("Italy", [pytest.approx(55.0)])
    profitable = _table_with(at, "Profitable days, 2 h")
    italy = profitable[profitable["Area"] == "Italy"].iloc[0]
    assert (italy["Days"], italy["Profitable days, 2 h"]) == (4, 3)
    assert italy["Year"] == "2026 (partial)"
    assert (italy["2 h vs threshold"], italy["4 h vs threshold"]) == ("below 200", "below 200")
    assert any("about 200 cycles a year" in c.value for c in at.caption)
    assert any("85 % round-trip efficiency" in c.value for c in at.caption)


def test_daily_spread_scatter_needs_enough_days(metrics_fixture) -> None:
    _spread_tables()
    folder = paths.processed_dir() / "metrics"
    spread = pd.read_parquet(folder / "daily_spread.parquet")
    spread.loc[spread["area"] == "IT", "solar_share_daily"] = float("nan")
    storage.write_parquet(spread, folder / "daily_spread.parquet")
    at = _spread_page().run()
    assert not at.exception
    assert any("Not enough days" in i.value for i in at.info)
    assert len(at.get("plotly_chart")) == 4


def test_daily_spread_empty_table_shows_info(metrics_fixture) -> None:
    _spread_tables()
    folder = paths.processed_dir() / "metrics"
    spread = pd.read_parquet(folder / "daily_spread.parquet")
    storage.write_parquet(spread.iloc[:0], folder / "daily_spread.parquet")
    at = _spread_page().run()
    assert not at.exception
    assert any("No daily spread data" in i.value for i in at.info)


def test_daily_spread_profitable_days_per_year_flag_threshold(metrics_fixture) -> None:
    _spread_tables()
    folder = paths.processed_dir() / "metrics"
    days = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    full = pd.DataFrame(
        {
            "area": "IT",
            "local_date": days,
            "month": days.to_period("M").to_timestamp(),
            "hours": 24,
            "spread_eur_mwh": 10.0,
            "arbitrage_2h_eur_mw": [1.0 if i < 210 else -1.0 for i in range(len(days))],
            "arbitrage_4h_eur_mw": [1.0 if i < 150 else -1.0 for i in range(len(days))],
            "solar_share_daily": 0.2,
        }
    )
    old = pd.read_parquet(folder / "daily_spread.parquet")
    old = old[~((old["area"] == "IT") & (old["local_date"].dt.year == 2025))]
    storage.write_parquet(
        pd.concat([old, full], ignore_index=True), folder / "daily_spread.parquet"
    )
    hourly = pd.read_parquet(folder / "gas_influence_hourly.parquet")
    early = hourly.assign(local_date=pd.Timestamp("2025-01-01"))
    storage.write_parquet(
        pd.concat([early, hourly], ignore_index=True), folder / "gas_influence_hourly.parquet"
    )
    at = _spread_page().run()
    assert not at.exception
    table = _table_with(at, "Profitable days, 2 h")
    row = table[(table["Area"] == "Italy") & table["Year"].str.startswith("2025")].iloc[0]
    assert row["Year"] == "2025"  # full year inside the period
    assert (row["Profitable days, 2 h"], row["2 h vs threshold"]) == (210, "reaches 200")
    assert (row["Profitable days, 4 h"], row["4 h vs threshold"]) == (150, "below 200")


def _europe_tables(with_spain: bool = True) -> None:
    """Two hours of December 2025 and one of January 2026; IT and ES with load, FR without."""
    folder = paths.processed_dir() / "metrics"
    ts = pd.to_datetime(["2025-12-30 12:00", "2025-12-31 12:00", "2026-01-02 12:00"], utc=True)
    spec = {
        "IT": ([100.0, 200.0, 300.0], [1000.0, 3000.0, 1000.0]),
        "ES": ([50.0, 100.0, 60.0], [1000.0, 1000.0, 1000.0]),
        "FR": ([80.0, 100.0, 90.0], [None, None, None]),
    }
    if not with_spain:
        del spec["ES"]
    frames = [
        pd.DataFrame(
            {"area": a, "timestamp": ts, "price_eur_mwh": p, "load_mw": np.array(load, dtype=float)}
        )
        for a, (p, load) in spec.items()
    ]
    storage.write_parquet(pd.concat(frames, ignore_index=True), folder / "prices_hourly.parquet")
    shares = {"IT": [True, False, True], "ES": [False, False, False], "FR": [True, True, True]}
    gas = pd.concat(
        [
            pd.DataFrame(
                {
                    "area": a,
                    "timestamp": ts,
                    "local_date": pd.to_datetime(["2025-12-30", "2025-12-31", "2026-01-02"]),
                    "influenced": flags,
                }
            )
            for a, flags in shares.items()
        ],
        ignore_index=True,
    )
    storage.write_parquet(gas, folder / "gas_influence_hourly.parquet")


def _europe_page() -> AppTest:
    return AppTest.from_file(str(APP / "pages" / "5_Europe.py"), default_timeout=60)


def test_europe_headline_tables_and_chart_values(metrics_fixture) -> None:
    _europe_tables()
    at = _europe_page().run()
    assert not at.exception
    # IT load-weighted (100*1000 + 200*3000) / 4000 = 175; ES 75 -> +133%; simple 150 vs 75 -> +100%
    assert "Italy paid 133% more than Spain in 2025" in [h.value for h in at.header]
    assert any("On simple means the difference is +100%" in c.value for c in at.caption)
    table = at.dataframe[0].value
    italy = table[table["Country"] == "Italy"].iloc[0]
    assert (italy["Load-weighted (EUR/MWh)"], italy["Simple mean (EUR/MWh)"]) == (
        "€175.0",
        "€150.0",
    )
    assert italy["Headline basis"] == "load-weighted"
    france = table[table["Country"] == "France"].iloc[0]
    assert france["Load-weighted (EUR/MWh)"] == "n/a"
    assert france["Simple mean (EUR/MWh)"] == "€90.0"
    assert france["Headline basis"] == "simple mean"
    charts_ = at.get("plotly_chart")
    assert len(charts_) == 2
    line = {str(t["name"]): _decode(t["y"]) for t in json.loads(charts_[0].proto.spec)["data"]}
    assert line["Italy"] == [pytest.approx(175.0), pytest.approx(300.0)]
    assert line["Spain"] == [pytest.approx(75.0), pytest.approx(60.0)]
    assert line["France"] == [pytest.approx(90.0), pytest.approx(90.0)]
    spec = json.loads(charts_[1].proto.spec)
    bars = {str(t["name"]): _decode(t["y"]) for t in spec["data"]}
    # 2025 is the latest full year: IT 1 of 2 hours influenced, ES 0, FR 2 of 2
    assert bars == {"France": [100.0], "Italy": [50.0], "Spain": [0.0]}
    assert "2025" in spec["layout"]["title"]["text"]


def _march_benchmark(replication: list[dict] | None) -> AppTest:
    """IT March 2026: price 100 (load 3000) for day 1 and 200 (load 1000) for day 2."""
    folder = paths.processed_dir() / "metrics"
    hourly = pd.read_parquet(folder / "prices_hourly.parquet")
    it = hourly["area"] == "IT"
    first = hourly["timestamp"] < hourly[it]["timestamp"].iloc[24]
    hourly.loc[it & first, ["price_eur_mwh", "load_mw"]] = [100.0, 3000.0]
    hourly.loc[it & ~first, ["price_eur_mwh", "load_mw"]] = [200.0, 1000.0]
    storage.write_parquet(hourly, folder / "prices_hourly.parquet")
    if replication is not None:
        (paths.reports_dir() / "replication.json").write_text(json.dumps({"results": replication}))
    return _europe_page().run()


def test_europe_benchmark_caption_computed_from_data(metrics_fixture) -> None:
    paths.reports_dir().mkdir(parents=True, exist_ok=True)
    rep = [
        {
            "id": "R7", "description": "d", "ember_value": 143, "our_value": 125.0,
            "difference": -18.0, "unit": "EUR/MWh", "status": "deviation", "note": "",
            "source": "s", "tolerance": 3,
        }
    ]  # fmt: skip
    at = _march_benchmark(rep)
    assert not at.exception
    text = " ".join(c.value for c in at.caption)
    assert "simple mean 150.0 against Ember's 143 (load-weighted 125.0)" in text


def test_europe_benchmark_caption_neutral_without_replication(metrics_fixture) -> None:
    at = _march_benchmark(None)
    assert not at.exception
    text = " ".join(c.value for c in at.caption)
    assert "against Ember's" not in text
    assert "143" not in text


def test_europe_without_spain_uses_neutral_headline(metrics_fixture) -> None:
    _europe_tables(with_spain=False)
    at = _europe_page().run()
    assert not at.exception
    assert "Italy's average day-ahead price was €175/MWh in 2025" in [h.value for h in at.header]


def test_europe_empty_table_shows_info(metrics_fixture) -> None:
    _europe_tables()
    folder = paths.processed_dir() / "metrics"
    prices = pd.read_parquet(folder / "prices_hourly.parquet")
    storage.write_parquet(prices.iloc[:0], folder / "prices_hourly.parquet")
    at = _europe_page().run()
    assert not at.exception
    assert any("No Italian price data" in i.value for i in at.info)


def _explorer_page() -> AppTest:
    return AppTest.from_file(str(APP / "pages" / "6_Data_explorer.py"), default_timeout=60)


def test_explorer_filters_reduce_rows(metrics_fixture) -> None:
    at = _explorer_page().run()
    assert not at.exception
    assert at.sidebar.selectbox[0].options == ["prices_hourly", "gas_influence_hourly"]
    # default: first area only (IT), whole period: 48 hourly rows
    assert at.dataframe[0].value["area"].unique().tolist() == ["IT"]
    assert len(at.dataframe[0].value) == 48
    assert "prices_hourly: 48 rows match your filters" in [h.value for h in at.header]
    at.sidebar.multiselect[0].set_value(["IT", "ES"]).run()
    assert len(at.dataframe[0].value) == 96
    at.sidebar.date_input[0].set_value((date(2026, 3, 2), date(2026, 3, 2))).run()
    assert not at.exception
    frame = at.dataframe[0].value
    assert len(frame) == 48  # one local day x two areas
    assert set(frame["area"]) == {"IT", "ES"}
    assert any("contains all 48 filtered rows" in c.value for c in at.caption)


def test_explorer_chart_follows_column_choice(metrics_fixture) -> None:
    at = _explorer_page().run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 1
    at.selectbox[1].set_value("load_mw").run()
    assert not at.exception
    spec = json.loads(at.get("plotly_chart")[0].proto.spec)
    assert "load_mw" in spec["layout"]["title"]["text"]
    assert any("timestamp" in o for o in at.selectbox[0].options)


def test_explorer_other_table_without_area_filter_columns(metrics_fixture) -> None:
    at = _explorer_page().run()
    at.sidebar.selectbox[0].set_value("gas_influence_hourly").run()
    assert not at.exception
    assert len(at.dataframe[0].value) == 48
    assert {"srmc_eur_mwh", "gap_eur_mwh"} <= set(at.dataframe[0].value.columns)


def test_explorer_all_null_y_shows_info_not_error(metrics_fixture) -> None:
    folder = paths.processed_dir() / "metrics"
    gas = pd.read_parquet(folder / "gas_influence_hourly.parquet")
    gas["srmc_eur_mwh"] = float("nan")
    storage.write_parquet(gas, folder / "gas_influence_hourly.parquet")
    at = _explorer_page().run()
    at.sidebar.selectbox[0].set_value("gas_influence_hourly").run()
    at.selectbox[1].set_value("srmc_eur_mwh").run()
    assert not at.exception
    assert any("No values to chart" in i.value for i in at.info)
    assert not at.get("plotly_chart")


def test_explorer_export_cap_caption(metrics_fixture, monkeypatch) -> None:
    monkeypatch.setenv("EXPLORER_EXPORT_ROWS", "10")
    at = _explorer_page().run()
    assert not at.exception
    assert any("capped at the first 10 of 48 filtered rows" in c.value for c in at.caption)


def _reports(tmp_reports: Path) -> None:
    tmp_reports.mkdir(parents=True, exist_ok=True)
    results = [
        {"check": "schema", "dataset": "d", "area": "IT", "status": "pass", "detail": "ok"},
        {"check": "coverage", "dataset": "d", "area": "ES", "status": "warn", "detail": "gap"},
        {"check": "range", "dataset": "d", "area": "FR", "status": "fail", "detail": "bad"},
        {"check": "range", "dataset": "d", "area": "DE_LU", "status": "warn", "detail": "odd"},
    ]
    (tmp_reports / "quality.json").write_text(
        json.dumps({"summary": {"pass": 1, "warn": 2, "fail": 1}, "results": results})
    )
    rep = [
        {"id": "R1", "description": "a", "ember_value": 1, "unit": "x", "tolerance": 1,
         "source": "s", "note": "", "our_value": 1.1, "difference": 0.1, "status": "match"},
        {"id": "R3", "description": "b", "ember_value": 14, "unit": "x", "tolerance": 3,
         "source": "s", "note": "benchmark note", "our_value": 85.0, "difference": 71.0,
         "status": "deviation"},
    ]  # fmt: skip
    (tmp_reports / "replication.json").write_text(json.dumps({"results": rep}))


def _method_page() -> AppTest:
    return AppTest.from_file(
        str(APP / "pages" / "7_Methodology_and_quality.py"), default_timeout=60
    )


def test_methodology_quality_tiles_filter_and_replication(metrics_fixture) -> None:
    _reports(paths.reports_dir())
    at = _method_page().run()
    assert not at.exception
    assert [(m.label, m.value) for m in at.metric] == [
        ("Checks: pass", "1"),
        ("Checks: warn", "2"),
        ("Checks: fail", "1"),
    ]
    frames = [d.value for d in at.dataframe]
    assert len(frames[0]) == 3  # non-pass rows
    at.multiselect(key="quality_status").set_value(["warn"]).run()
    assert not at.exception
    assert len(at.dataframe[0].value) == 2
    repl = at.dataframe[1].value
    assert list(repl["status"]) == ["match", "deviation"]
    assert any("R3" in w.value and "benchmark note" in w.value for w in at.warning)


def test_methodology_quality_missing_reports_show_info(
    metrics_fixture, monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)
    at = _method_page().run()
    assert not at.exception
    texts = " ".join(i.value for i in at.info)
    assert "Quality report not available" in texts
    assert "Replication report not available" in texts
    assert "docs/methodology.md" in texts


DOC = """# Title
See [the dictionary](data-dictionary.md) and [ADR](adr/0002.md#x).
![chart alt](img/chart.png) and ![web](https://example.com/a.png)
[![badge alt](badge.png)](other.md)
[site](https://example.com) and [anchor](#section) and [mail](mailto:a@b.c)

```
[keep](keep.md) ![keep](keep.png)
```

after [x](y.md)
"""


def test_methodology_doc_links_and_images_rendered(metrics_fixture, monkeypatch, tmp_path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "methodology.md").write_text(DOC, encoding="utf-8")
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)
    at = _method_page().run()
    assert not at.exception
    md = next(m.value for m in at.markdown if m.value.startswith("# Title"))
    assert "See the dictionary and ADR." in md
    assert "chart alt and ![web](https://example.com/a.png)" in md
    assert "\nbadge alt\n" in md
    assert "[site](https://example.com)" in md
    assert "[anchor](#section)" in md
    assert "[mail](mailto:a@b.c)" in md
    assert "[keep](keep.md) ![keep](keep.png)" in md
    assert "after x" in md
    assert "data-dictionary.md" not in md
    assert "other.md" not in md
    assert "badge.png" not in md


def _buttons(at: AppTest) -> int:
    return len(at.get("download_button"))


def _title(chart: object) -> str:
    """The message title of a chart (the bold part, without the subtitle)."""
    text = json.loads(chart.proto.spec)["layout"]["title"]["text"]  # type: ignore[attr-defined]
    return text.removeprefix("<b>").split("</b>")[0]


def test_spread_charts_have_data_tables_and_csv(metrics_fixture) -> None:
    _spread_tables()
    at = _spread_page().run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 5
    assert _buttons(at) == 5


def test_evening_charts_have_data_tables_and_csv(metrics_fixture) -> None:
    _evening_tables()
    at = _evening_page().run()
    assert not at.exception
    assert _buttons(at) == len(at.get("plotly_chart")) >= 3


def test_europe_charts_have_data_tables_and_csv(metrics_fixture) -> None:
    _europe_tables()
    at = _europe_page().run()
    assert not at.exception
    assert _buttons(at) == len(at.get("plotly_chart")) == 2


def test_gas_influence_charts_have_data_tables_and_csv(metrics_fixture) -> None:
    _gas_tables()
    at = _page().run()
    assert not at.exception
    assert _buttons(at) == len(at.get("plotly_chart")) >= 4


def test_solar_charts_have_data_tables_and_csv(metrics_fixture) -> None:
    _window_tables()
    at = _solar_page().run()
    assert not at.exception
    assert _buttons(at) == len(at.get("plotly_chart")) >= 3


def test_solar_window_title_flips_when_prices_are_reversed(metrics_fixture) -> None:
    _window_tables()
    _load_weighted_prices()  # Italy: solar hours 85, gas-peak hours 125 (load-weighted)
    at = _solar_page().run()
    assert not at.exception
    titles_ = [_title(c) for c in at.get("plotly_chart")]
    assert titles_[0] == "Italy: solar-hour prices were 32% below gas-peak prices"
    assert titles_[2] == "Italy: solar-rich prices were 50% below gas-dependent prices"
    folder = paths.processed_dir() / "metrics"
    prices = pd.read_parquet(folder / "prices_hourly.parquet")
    prices["price_eur_mwh"] = [200.0, 100.0, 100.0, 40.0, 200.0]  # solar 175, gas peak 55
    storage.write_parquet(prices, folder / "prices_hourly.parquet")
    mix = pd.read_parquet(folder / "mix_classes_monthly.parquet")
    swap_mix = {"gas_dependent": "solar_rich", "solar_rich": "gas_dependent"}
    mix["mix_class"] = mix["mix_class"].map(swap_mix)
    storage.write_parquet(mix, folder / "mix_classes_monthly.parquet")
    at = _solar_page().run()
    assert not at.exception
    flipped = [_title(c) for c in at.get("plotly_chart")]
    assert flipped[0] == "Italy: solar-hour prices were 218% above gas-peak prices"
    assert flipped[2] == "Italy: solar-rich prices were 100% above gas-dependent prices"


def test_home_title_flips_with_the_data(metrics_fixture) -> None:
    _extra_tables()
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    assert "Italian power averaged" in _title(at.get("plotly_chart")[0])
    assert "above Spain's" in _title(at.get("plotly_chart")[0])
    folder = paths.processed_dir() / "metrics"
    prices = pd.read_parquet(folder / "prices_hourly.parquet")
    swap = {"IT": "ES", "ES": "IT"}
    prices["area"] = prices["area"].map(lambda a: swap.get(a, a))
    storage.write_parquet(prices, folder / "prices_hourly.parquet")
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert "below Spain's" in _title(at.get("plotly_chart")[0])


def test_home_tiles_are_nan_safe(metrics_fixture) -> None:
    _extra_tables()
    folder = paths.processed_dir() / "metrics"
    prices = pd.read_parquet(folder / "prices_hourly.parquet")
    prices["price_eur_mwh"] = float("nan")
    storage.write_parquet(prices, folder / "prices_hourly.parquet")
    spread = pd.read_parquet(folder / "daily_spread.parquet")
    spread["spread_eur_mwh"] = float("nan")
    storage.write_parquet(spread, folder / "daily_spread.parquet")
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    values = [m.value for m in at.metric]
    assert values[0] == "n/a"
    assert values[2] == "n/a"
    assert "nan" not in " ".join(values).lower()
    assert "nan" not in _captions(at).lower()


def test_home_empty_gas_influence_shows_info(metrics_fixture) -> None:
    folder = paths.processed_dir() / "metrics"
    hourly = pd.read_parquet(folder / "gas_influence_hourly.parquet")
    storage.write_parquet(hourly.iloc[:0], folder / "gas_influence_hourly.parquet")
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    assert any("No gas influence data" in i.value for i in at.info)


def test_evening_peak_default_season_is_summer(metrics_fixture) -> None:
    _evening_tables()
    folder = paths.processed_dir() / "metrics"
    profile = pd.read_parquet(folder / "daily_profile_seasonal.parquet")
    other = profile.assign(season="summer")
    later = profile.assign(season="autumn")
    storage.write_parquet(
        pd.concat([profile, other, later], ignore_index=True),
        folder / "daily_profile_seasonal.parquet",
    )
    at = _evening_page().run()
    assert not at.exception
    assert at.selectbox(key="duck_season").value == "summer"


def test_evening_peak_multi_area_title_does_not_pick_an_area(metrics_fixture) -> None:
    _evening_tables()
    folder = paths.processed_dir() / "metrics"
    daily = pd.read_parquet(folder / "evening_peak_daily.parquet")
    both = pd.concat(
        [daily.assign(area="IT_NORD"), daily.assign(area="ES", battery_mw=300.0)],
        ignore_index=True,
    )
    storage.write_parquet(
        pd.concat([daily, both], ignore_index=True), folder / "evening_peak_daily.parquet"
    )
    at = _evening_page().run()
    at.sidebar.multiselect[0].set_value(["IT_NORD", "ES"]).run()
    assert not at.exception
    heads = [_title(c) for c in at.get("plotly_chart")[:2]]
    assert heads == [
        "Monthly battery share of evening-peak demand, by area",
        "Monthly fossil share of evening-peak demand, by area",
    ]
    at.sidebar.multiselect[0].set_value(["ES"]).run()
    assert "of Spain's evening peak" in _title(at.get("plotly_chart")[0])


def test_explorer_export_rows_is_validated(metrics_fixture, monkeypatch) -> None:
    monkeypatch.setenv("EXPLORER_EXPORT_ROWS", "lots")
    at = _explorer_page().run()
    assert not at.exception
    assert any("contains all 48 filtered rows" in c.value for c in at.caption)
    monkeypatch.setenv("EXPLORER_EXPORT_ROWS", "0")
    at = _explorer_page().run()
    assert not at.exception
    assert any("capped at the first 1 of 48 filtered rows" in c.value for c in at.caption)


def test_home_title_compares_common_months_load_weighted(metrics_fixture) -> None:
    _extra_tables()
    folder = paths.processed_dir() / "metrics"
    ts = pd.to_datetime(["2026-01-15 12:00", "2026-02-15 12:00"], utc=True)
    rows = [
        ("IT", ts[0], 100.0),  # January: Italy only
        ("IT", ts[1], 300.0),
        ("ES", ts[1], 200.0),
    ]
    prices = pd.DataFrame(rows, columns=["area", "timestamp", "price_eur_mwh"])
    prices["load_mw"] = 1000.0
    storage.write_parquet(prices, folder / "prices_hourly.parquet")
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    # common month only (February): 300 against 200; over all months Italy's mean would be 200
    assert _title(at.get("plotly_chart")[0]) == (
        "Italian power averaged 50% above Spain's since Feb 2026"
    )


def test_home_title_neutral_when_rounded_gap_is_zero(metrics_fixture) -> None:
    _extra_tables()
    folder = paths.processed_dir() / "metrics"
    prices = pd.read_parquet(folder / "prices_hourly.parquet")
    prices = prices[prices["area"].isin(["IT", "ES"])]
    prices.loc[prices["area"] == "ES", "price_eur_mwh"] = prices.loc[
        prices["area"] == "IT", "price_eur_mwh"
    ].to_numpy()
    storage.write_parquet(prices, folder / "prices_hourly.parquet")
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert _title(at.get("plotly_chart")[0]) == (
        "Italian power averaged the same as Spain's since Mar 2026"
    )


def test_gas_influence_title_weights_months_by_intervals(metrics_fixture) -> None:
    _gas_tables()
    folder = paths.processed_dir() / "metrics"
    hourly = pd.read_parquet(folder / "gas_influence_hourly.parquet")
    it = hourly[hourly["area"] == "IT"].sort_values("timestamp").reset_index(drop=True)
    first, second = it.iloc[:24].copy(), it.iloc[24:30].copy()
    first["influenced"] = True
    second["influenced"] = False
    second["month"] = pd.Timestamp("2026-04-01")
    rest = hourly[hourly["area"] != "IT"]
    storage.write_parquet(
        pd.concat([rest, first, second], ignore_index=True),
        folder / "gas_influence_hourly.parquet",
    )
    at = _page().run()
    assert not at.exception
    # 24 influenced of 30 intervals = 80%; the unweighted mean of the two months would be 50%
    assert _title(at.get("plotly_chart")[0]) == (
        "Gas set the price in 80% of Italian hourly intervals in the selected period"
    )


def test_explorer_local_date_filter_counts_23_hours_on_spring_dst_day(metrics_fixture) -> None:
    """2026-03-29 is 23 local hours long: the local-date filter must keep exactly those rows."""
    folder = paths.processed_dir() / "metrics"
    ts = pd.date_range("2026-03-28 22:00", "2026-03-30 01:00", freq="1h", tz="Europe/Rome")
    frame = pd.DataFrame(
        {
            "area": "IT",
            "timestamp": ts.tz_convert("UTC"),
            "price_eur_mwh": 100.0,
            "load_mw": 1000.0,
        }
    )
    storage.write_parquet(frame, folder / "prices_hourly.parquet")
    at = _explorer_page().run()
    at.sidebar.date_input[0].set_value((date(2026, 3, 29), date(2026, 3, 29))).run()
    assert not at.exception
    assert "prices_hourly: 23 rows match your filters" in [h.value for h in at.header]
    local = at.dataframe[0].value["timestamp"].dt.tz_localize("UTC").dt.tz_convert("Europe/Rome")
    assert len(set(local.dt.date)) == 1
    assert sorted(local.dt.hour) == [*range(0, 2), *range(3, 24)]


def test_home_weighted_means_ignore_load_without_price(metrics_fixture) -> None:
    _extra_tables()
    folder = paths.processed_dir() / "metrics"
    prices = pd.read_parquet(folder / "prices_hourly.parquet")
    extra = prices[prices["area"] == "IT"].iloc[:1].copy()
    extra["timestamp"] = pd.Timestamp("2026-03-03 12:30", tz="UTC")
    extra["price_eur_mwh"] = float("nan")
    extra["load_mw"] = 100000.0
    storage.write_parquet(
        pd.concat([prices, extra], ignore_index=True), folder / "prices_hourly.parquet"
    )
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert not at.exception
    # prices run 100..123 each day: the mean is 111.5 whatever load the missing price carries
    assert at.metric[0].value == "€112/MWh"
    line = {
        str(t["name"]): _decode(t["y"])
        for t in json.loads(at.get("plotly_chart")[0].proto.spec)["data"]
    }
    assert line["Italy"] == [pytest.approx(111.5)]


def test_home_titles_state_the_period_and_gas_tile_wording(metrics_fixture) -> None:
    _extra_tables()
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    assert "since Mar 2026" in _title(at.get("plotly_chart")[0])
    assert at.metric[1].label.startswith("Hours priced at or above gas power cost")
