import io
import zipfile

import pandas as pd

from italy_power.sources import eex_auctions


def _report(with_status: bool = True) -> bytes:
    header = ["Date", "Time", "Auction Name", "Contract", "Status", "Auction Price €/tCO2"]
    rows = [
        [None] * 6,
        [None, None, None, "Public", None, None],
        [None, "More information", None, None, None, None],
        [None] * 6,
        [None, None, None, None, None, "Prices"],
        header,
        ["2026-11-27", "11:00", "Auction 4. Period DE", "T3PA", "successful", 84.31],
        ["2026-11-26", "11:00", "Auction 4. Period CAP3 EU", "T3PA", "successful", 83.15],
        ["2026-11-25", "11:00", "Auction 4. Period CAP3 EU", "T3PA", "cancelled", None],
    ]
    if not with_status:
        rows = [[c for i, c in enumerate(r) if i != 4] for r in rows]
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, header=False, index=False)
    return buf.getvalue()


def test_parse_keeps_successful_auctions() -> None:
    df = eex_auctions.parse_auction_report(_report())
    assert list(df.columns) == ["date", "auction", "price_eur_t"]
    assert df["price_eur_t"].tolist() == [84.31, 83.15]
    assert df["date"].tolist() == [pd.Timestamp("2026-11-27"), pd.Timestamp("2026-11-26")]


def test_parse_tolerates_missing_status_column() -> None:
    df = eex_auctions.parse_auction_report(_report(with_status=False))
    assert df["price_eur_t"].tolist() == [84.31, 83.15]


def test_archive_reports_selects_only_requested_years() -> None:
    buf = io.BytesIO()
    prefix = "report-2012-2025-data/"
    with zipfile.ZipFile(buf, "w") as z:
        for year in (2022, 2023, 2024):
            z.writestr(f"{prefix}report-{year}-data.xlsx", _report())
    frames = eex_auctions._archive_reports(buf.getvalue(), {2023, 2024})
    assert len(frames) == 2
