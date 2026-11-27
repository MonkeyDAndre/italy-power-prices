import io

import pandas as pd
import pytest

from italy_power.sources import worldbank


def _pink_sheet(unit: str = "($/mmbtu)") -> bytes:
    rows = [
        ["World Bank Commodity Price Data (The Pink Sheet)", None, None],
        ["monthly prices in nominal US dollars, 1960 to present", None, None],
        ["(monthly series are available only in nominal US dollars)", None, None],
        ["Updated on November 03, 2026", None, None],
        [None, "Crude oil, average", "Natural gas, Europe"],
        [None, "($/bbl)", unit],
        ["2024M01", 78.9, 9.84],
        ["2024M02", 80.1, "…"],
        ["2026M10", 65.0, 31.2],
    ]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame([["x"]]).to_excel(
            writer, sheet_name="Mismatch Details", header=False, index=False
        )
        pd.DataFrame(rows).to_excel(writer, sheet_name="Monthly Prices", header=False, index=False)
    return buf.getvalue()


def test_parse_monthly_prices() -> None:
    df = worldbank.parse_monthly_prices(_pink_sheet())
    assert list(df.columns) == ["month", "usd_per_mmbtu"]
    assert df["month"].tolist() == [pd.Timestamp("2024-01-01"), pd.Timestamp("2026-10-01")]
    assert df["usd_per_mmbtu"].tolist() == [9.84, 31.2]  # "…" (missing) is dropped


def test_parse_rejects_unexpected_unit() -> None:
    with pytest.raises(ValueError, match="unit"):
        worldbank.parse_monthly_prices(_pink_sheet(unit="($/kg)"))
