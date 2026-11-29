from datetime import date

from italy_power import config, paths


def test_period_and_timezone() -> None:
    assert date(2024, 1, 1) == config.START_DATE
    assert config.LOCAL_TZ == "Europe/Rome"


def test_seven_italian_zones() -> None:
    assert config.ITALIAN_ZONES == (
        "IT_NORD",
        "IT_CNOR",
        "IT_CSUD",
        "IT_SUD",
        "IT_CALA",
        "IT_SICI",
        "IT_SARD",
    )


def test_datasets_cover_expected_areas() -> None:
    by_name = {d.name: d for d in config.ENTSOE_DATASETS}
    assert set(by_name) == {"day_ahead_prices", "load", "generation"}
    assert set(config.ITALIAN_ZONES) | set(config.NEIGHBOURS) == set(
        by_name["day_ahead_prices"].areas
    )
    for name in ("load", "generation"):
        assert by_name[name].areas == (config.ITALY, *config.ITALIAN_ZONES, *config.NEIGHBOURS)


def test_paths_follow_env_override(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ITALY_POWER_DATA_DIR", str(tmp_path))
    assert paths.raw_dir() == tmp_path / "raw"
    assert paths.interim_dir() == tmp_path / "interim"
    assert paths.processed_dir() == tmp_path / "processed"


def test_energy_conversion_constant() -> None:
    assert abs(config.MWH_PER_MMBTU - 0.293071) < 1e-9


def test_download_parallelism_is_high_but_rate_guarded() -> None:
    # ENTSO-E allows 400 requests/min per token; the guard stays well under it.
    assert config.ENTSOE_WORKERS >= 12
    assert 0 < config.ENTSOE_MAX_REQUESTS_PER_MIN <= 250


def test_area_time_zones() -> None:
    assert config.area_tz("IT") == "Europe/Rome"
    assert config.area_tz("ES") == "Europe/Rome"
    assert config.area_tz("GR") == "Europe/Athens"
