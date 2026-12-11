from datetime import date

import pandas as pd

from italy_power.validation import checks


def _hourly(start: str, end: str, area: str = "IT_NORD", value: float = 50.0) -> pd.DataFrame:
    ts = pd.date_range(start, end, freq="1h", tz="Europe/Rome", inclusive="left").tz_convert("UTC")
    return pd.DataFrame({"timestamp": ts, "value": value, "area": area})


def test_duplicates_fail() -> None:
    df = _hourly("2025-06-01", "2025-06-02")
    dup = pd.concat([df, df.iloc[:2]])
    assert checks.check_duplicates(df, "prices", "IT_NORD", ["timestamp"])[0].status == "pass"
    res = checks.check_duplicates(dup, "prices", "IT_NORD", ["timestamp"])[0]
    assert res.status == "fail"
    assert "2" in res.detail


def test_completeness_handles_dst_days() -> None:
    # 2025-03-30 has 23 hours and 2025-10-26 has 25: complete data must pass.
    # Checked separately: concatenated, the months between them would be fully missing days.
    spring = _hourly("2025-03-30", "2025-03-31")
    autumn = _hourly("2025-10-26", "2025-10-27")
    assert len(spring) == 23
    assert len(autumn) == 25
    assert checks.check_completeness(spring, "prices", "IT_NORD")[0].status == "pass"
    assert checks.check_completeness(autumn, "prices", "IT_NORD")[0].status == "pass"


def test_completeness_warns_on_gaps_and_flags_large_ones() -> None:
    # Missing data never stops the pipeline: gaps are warnings, large ones are flagged.
    df = _hourly("2025-01-01", "2025-05-01")  # 2879 hours
    small = df.drop(index=df.index[100:110])  # 10 missing < 1 %
    large = df.drop(index=df.index[100:200])  # 100 missing > 1 %, incl. three whole days
    small_res = checks.check_completeness(small, "prices", "IT_NORD")[0]
    large_res = checks.check_completeness(large, "prices", "IT_NORD")[0]
    assert small_res.status == "warn"
    assert "above" not in small_res.detail
    assert large_res.status == "warn"
    assert "above the 1% threshold" in large_res.detail


def test_completeness_after_switch_to_15_minutes() -> None:
    ts = pd.date_range(
        "2025-10-01", "2025-10-03", freq="15min", tz="Europe/Rome", inclusive="left"
    ).tz_convert("UTC")
    df = pd.DataFrame({"timestamp": ts, "value": 1.0, "area": "IT_NORD"})
    assert checks.check_completeness(df, "prices", "IT_NORD")[0].status == "pass"


def test_completeness_per_group_for_generation() -> None:
    base = _hourly("2025-06-01", "2025-06-03")
    gen = pd.concat(
        [
            base.assign(psr_type="Solar", direction="generation"),
            base.iloc[:-5].assign(psr_type="Fossil Gas", direction="generation"),
        ]
    )
    res = checks.check_completeness(gen, "generation", "IT", ["psr_type", "direction"])[0]
    assert res.status == "warn"  # 5 of 96 rows missing > 1 %: flagged, not fatal
    assert "above the 1% threshold" in res.detail
    assert "Fossil Gas" in res.detail


def test_resolution_reports_switch_date() -> None:
    df = pd.concat(
        [
            _hourly("2025-09-30", "2025-10-01"),
            pd.DataFrame(
                {
                    "timestamp": pd.date_range(
                        "2025-10-01", periods=96, freq="15min", tz="Europe/Rome"
                    ).tz_convert("UTC"),
                    "value": 1.0,
                    "area": "IT_NORD",
                }
            ),
        ]
    )
    res = checks.check_resolution(df, "prices", "IT_NORD")[0]
    assert res.status == "pass"
    assert "2025-10-01" in res.detail


def test_resolution_of_long_generation_table_is_per_series() -> None:
    hourly = _hourly("2025-06-01", "2025-06-02")
    df = pd.concat(
        [
            hourly.assign(psr_type="Solar", direction="generation"),
            hourly.assign(psr_type="Fossil Gas", direction="generation"),
        ]
    )
    res = checks.check_resolution(df, "generation", "IT", ["psr_type", "direction"])[0]
    assert "[60]" in res.detail


def test_range_warns_and_reports_discarded_values() -> None:
    # Values outside the physical range are discarded as missing, so the check only warns.
    df = _hourly("2025-06-01", "2025-06-02")
    assert checks.check_range(df, "prices", "IT_NORD", -500, 5000)[0].status == "pass"
    df.loc[3, "value"] = 9999.0
    res = checks.check_range(df, "prices", "IT_NORD", -500, 5000)[0]
    assert res.status == "warn"
    assert "1 values outside [-500, 5000] discarded as missing" in res.detail
    assert "9999.0" in res.detail


def test_coverage_warns_when_data_ends_early() -> None:
    df = _hourly("2024-01-01", "2024-02-01")
    res = checks.check_coverage(df, "prices", "IT_NORD", date(2024, 1, 1), date(2024, 3, 1))
    assert res[0].status == "warn"


def test_zonal_load_sum() -> None:
    zone_a = _hourly("2025-06-01", "2025-06-02", "A", 600.0)
    zone_b = _hourly("2025-06-01", "2025-06-02", "B", 400.0)
    zonal = pd.concat([zone_a, zone_b])
    good = _hourly("2025-06-01", "2025-06-02", "IT", 1010.0)
    bad = _hourly("2025-06-01", "2025-06-02", "IT", 1200.0)
    assert checks.check_zonal_load_sum(zonal, good)[0].status == "pass"
    assert checks.check_zonal_load_sum(zonal, bad)[0].status == "warn"


def test_gas_cross_source() -> None:
    days = pd.date_range("2026-10-01", "2026-10-31", freq="D")
    daily = pd.DataFrame({"date": days, "ttf_eur_mwh": 30.0})
    close = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "eur_mwh": [31.0]})
    far = pd.DataFrame({"month": [pd.Timestamp("2026-10-01")], "eur_mwh": [40.0]})
    assert checks.check_gas_cross_source(daily, close, "eex_ngp")[0].status == "pass"
    assert checks.check_gas_cross_source(daily, far, "eex_ngp")[0].status == "warn"


def _gen_series(psr: str, hours: list[int]) -> pd.DataFrame:
    ts = pd.Timestamp("2024-01-10", tz="UTC") + pd.to_timedelta(hours, unit="h")
    return pd.DataFrame(
        {"timestamp": ts, "psr_type": psr, "direction": "generation", "value": 1.0, "area": "IT"}
    )


def test_check_type_coverage_reports_sparse_series() -> None:
    df = pd.concat(
        [
            _gen_series("Solar", list(range(24))),
            _gen_series("Hydro Pumped Storage", list(range(6))),
        ]
    )
    [res] = checks.check_type_coverage(df, "generation", "IT")
    assert res.status == "pass"
    assert "Hydro Pumped Storage generation: 25.0%" in res.detail


def test_check_categories_present() -> None:
    no_solar = _gen_series("Fossil Gas", [0, 1])
    [res] = checks.check_categories_present(no_solar, "generation", "IT")
    assert res.status == "warn"
    assert "Solar" in res.detail
    both = pd.concat([no_solar, _gen_series("Solar", [0, 1])])
    [res] = checks.check_categories_present(both, "generation", "IT")
    assert res.status == "pass"


def _gen_months(area: str, types: tuple[str, ...], months: list[str]) -> pd.DataFrame:
    frames = []
    for m in months:
        start = pd.Timestamp(m)
        ts = pd.date_range(
            start, start + pd.offsets.MonthBegin(1), freq="1h", tz="Europe/Rome", inclusive="left"
        ).tz_convert("UTC")
        frames += [
            pd.DataFrame({"timestamp": ts, "psr_type": t, "direction": "generation", "value": 1.0})
            for t in types
        ]
    return pd.concat(frames, ignore_index=True).assign(area=area)


MAIN = ("Solar", "Fossil Gas", "Wind Onshore")


def test_main_type_coverage_warns_on_month_without_solar() -> None:
    df = pd.concat(
        [
            _gen_months("IT_SUD", MAIN, ["2024-04-01", "2024-06-01"]),
            _gen_months("IT_SUD", ("Fossil Gas", "Wind Onshore", "Biomass"), ["2024-05-01"]),
        ]
    )
    [res] = checks.check_main_type_coverage(df, "generation", "IT_SUD", {})
    assert res.check == "main_type_coverage"
    assert res.status == "warn"
    assert "2024-05" in res.detail
    assert "Solar" in res.detail
    assert "2024-04" not in res.detail


def test_main_type_coverage_warns_on_partial_month() -> None:
    df = _gen_months("IT_NORD", MAIN, ["2024-04-01", "2024-05-01"])
    may_solar = (df["psr_type"] == "Solar") & (
        df["timestamp"] >= pd.Timestamp("2024-05-20", tz="UTC")
    )
    [res] = checks.check_main_type_coverage(df[~may_solar], "generation", "IT_NORD", {})
    assert res.status == "warn"
    assert "2024-05" in res.detail


def test_main_type_coverage_passes_for_exempted_pair_and_rare_types() -> None:
    # Gas never reported in Sardinia (exempted); wind reported in only 1 of 3 months (not main).
    df = pd.concat(
        [
            _gen_months("IT_SARD", ("Solar",), ["2024-04-01", "2024-05-01", "2024-06-01"]),
            _gen_months("IT_SARD", ("Fossil Gas", "Wind Onshore"), ["2024-04-01"]),
        ]
    )
    exemptions = {("IT_SARD", "Fossil Gas"): "Sardinia has almost no gas-fired plants"}
    [res] = checks.check_main_type_coverage(df, "generation", "IT_SARD", exemptions)
    assert res.status == "pass"
    assert "Fossil Gas" in res.detail  # exemption is named in the detail


def test_main_type_coverage_ignores_solar_missing_at_night() -> None:
    # Some areas omit zero-valued night-time solar points: only midday hours count for Solar.
    df = _gen_months("IT_SARD", MAIN, ["2024-02-01", "2024-03-01"])
    hour = df["timestamp"].dt.tz_convert("Europe/Rome").dt.hour
    night_solar = (df["psr_type"] == "Solar") & ((hour < 7) | (hour > 17))
    [res] = checks.check_main_type_coverage(df[~night_solar], "generation", "IT_SARD", {})
    assert res.status == "pass"
    midday_gap = night_solar | ((df["psr_type"] == "Solar") & (hour == 12))
    [res] = checks.check_main_type_coverage(df[~midday_gap], "generation", "IT_SARD", {})
    assert res.status == "warn"
