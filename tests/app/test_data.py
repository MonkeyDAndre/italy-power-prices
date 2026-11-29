from datetime import date

from components import data


def test_views_and_query(metrics_fixture) -> None:
    out = data.query("SELECT area, count(*) AS n FROM prices_hourly GROUP BY area ORDER BY area")
    assert out.set_index("area")["n"].to_dict() == {"ES": 48, "IT": 48, "IT_NORD": 48}


def test_query_params(metrics_fixture) -> None:
    out = data.query("SELECT count(*) AS n FROM prices_hourly WHERE area = ?", ["IT"])
    assert out["n"].iloc[0] == 48


def test_available_areas_order(metrics_fixture) -> None:
    assert data.available_areas() == ["IT", "IT_NORD", "ES"]


def test_date_range(metrics_fixture) -> None:
    assert data.date_range() == (date(2026, 3, 2), date(2026, 3, 3))


def test_reports_missing_are_empty() -> None:
    assert data.load_quality() == {}


def test_local_time_sql_uses_each_area_time_zone() -> None:
    sql = f"""
        SELECT area, hour({data.LOCAL_TIME}) AS h
        FROM (VALUES ('IT', TIMESTAMPTZ '2025-06-01 10:00:00+00'),
                     ('GR', TIMESTAMPTZ '2025-06-01 10:00:00+00')) t(area, timestamp)
    """
    out = data.query(sql).set_index("area")["h"].to_dict()
    assert out == {"IT": 12, "GR": 13}
