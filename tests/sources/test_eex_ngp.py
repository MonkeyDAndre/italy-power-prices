import pandas as pd

from italy_power.sources import eex_ngp

CSV = (
    "﻿Index name;Delivery date;Index Value (€/MWh);Index Volume (MWh);Number of trades;\n"
    "TTF Neutral Gas Price 2026-11-26;2026-11-26;88.618;4446082;3937\n"
    "TTF Neutral Gas Price 2026-11-25;2026-11-25;91.62;3944900;3546\n"
)


def test_parse_ngp_csv() -> None:
    df = eex_ngp.parse_ngp_csv(CSV.encode("utf-8"))
    assert list(df.columns) == ["date", "ttf_eur_mwh", "volume_mwh", "trades"]
    assert df["date"].tolist() == [pd.Timestamp("2026-11-26"), pd.Timestamp("2026-11-25")]
    assert df["ttf_eur_mwh"].tolist() == [88.618, 91.62]


def test_merge_history_newest_wins_and_sorted() -> None:
    old = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-24", "2026-11-25"]),
            "ttf_eur_mwh": [90.0, 91.0],
            "volume_mwh": [1, 1],
            "trades": [1, 1],
        }
    )
    new = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-25", "2026-11-26"]),
            "ttf_eur_mwh": [91.62, 88.618],
            "volume_mwh": [2, 2],
            "trades": [2, 2],
        }
    )
    out = eex_ngp.merge_history(old, new)
    assert out["date"].tolist() == list(pd.to_datetime(["2026-11-24", "2026-11-25", "2026-11-26"]))
    assert out["ttf_eur_mwh"].tolist() == [90.0, 91.62, 88.618]


def test_merge_history_from_empty() -> None:
    new = eex_ngp.parse_ngp_csv(CSV.encode("utf-8"))
    assert len(eex_ngp.merge_history(pd.DataFrame(), new)) == 2
