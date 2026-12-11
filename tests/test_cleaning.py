from datetime import date

import pandas as pd

from italy_power import cleaning, storage


def _series(values: list[float], area: str = "CH") -> pd.DataFrame:
    ts = pd.date_range("2026-12-03 20:00", periods=len(values), freq="1h", tz="UTC")
    return pd.DataFrame({"timestamp": ts, "value": values, "area": area})


def test_split_out_of_range_keeps_valid_rows_and_returns_the_rest() -> None:
    df = _series([9_068.0, 20_836_580.0, 5_555.0, -1.0])
    clean, discarded = cleaning.split_out_of_range(df, "load", "CH", 0.0, 120_000.0)
    assert clean["value"].tolist() == [9_068.0, 5_555.0]
    assert discarded["value"].tolist() == [20_836_580.0, -1.0]
    assert set(discarded["dataset"]) == {"load"}
    assert set(discarded["area"]) == {"CH"}
    assert discarded[["low", "high"]].drop_duplicates().to_numpy().tolist() == [[0.0, 120_000.0]]


def test_split_out_of_range_with_nothing_to_discard() -> None:
    df = _series([1.0, 2.0])
    clean, discarded = cleaning.split_out_of_range(df, "load", "CH", 0.0, 120_000.0)
    assert len(clean) == 2
    assert discarded.empty


def test_read_clean_raw_applies_the_dataset_range() -> None:
    storage.write_parquet(
        _series([9_068.0, 20_836_580.0]),
        storage.raw_path("entsoe", "load", "CH", date(2026, 12, 1)),
    )
    clean, discarded = cleaning.read_clean_raw("load", "CH")
    assert clean["value"].tolist() == [9_068.0]
    assert discarded["value"].tolist() == [20_836_580.0]


def test_read_clean_raw_of_missing_area_is_empty() -> None:
    clean, discarded = cleaning.read_clean_raw("load", "CH")
    assert clean.empty
    assert discarded.empty


def test_discarded_log_is_written_with_header_even_when_empty(tmp_path) -> None:
    path = tmp_path / "discarded_values.csv"
    cleaning.write_discarded_log([], path)
    assert path.read_text(encoding="utf-8").splitlines()[0].startswith("dataset,area,timestamp")
    _, discarded = cleaning.split_out_of_range(
        _series([20_836_580.0]), "load", "CH", 0.0, 120_000.0
    )
    cleaning.write_discarded_log([discarded], path)
    log = pd.read_csv(path)
    assert len(log) == 1
    assert log.loc[0, "value"] == 20_836_580.0
    assert log.loc[0, "timestamp"] == "2026-12-03T20:00:00+00:00"
