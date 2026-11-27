import pandas as pd

from italy_power.sources import ecb

CSV = (
    "KEY,FREQ,CURRENCY,TIME_PERIOD,OBS_VALUE,OBS_STATUS\n"
    "EXR.D.USD.EUR.SP00.A,D,USD,2026-11-26,1.0975,A\n"
    "EXR.D.USD.EUR.SP00.A,D,USD,2026-11-27,1.0957,A\n"
)


def test_parse_rates() -> None:
    df = ecb.parse_rates(CSV.encode())
    assert list(df.columns) == ["date", "usd_per_eur"]
    assert df["date"].tolist() == [pd.Timestamp("2026-11-26"), pd.Timestamp("2026-11-27")]
    assert df["usd_per_eur"].tolist() == [1.0975, 1.0957]
