"""Project-wide configuration: areas, datasets, sources, thresholds and constants."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

START_DATE = date(2024, 1, 1)
LOCAL_TZ = "Europe/Rome"
# Local time of each area, so that hour windows and local days mean the same clock hours in every
# country. Areas not listed use LOCAL_TZ (all the others are on Central European Time).
AREA_TZ: dict[str, str] = {"GR": "Europe/Athens"}


def area_tz(area: str) -> str:
    return AREA_TZ.get(area, LOCAL_TZ)


ITALIAN_ZONES: tuple[str, ...] = (
    "IT_NORD",
    "IT_CNOR",
    "IT_CSUD",
    "IT_SUD",
    "IT_CALA",
    "IT_SICI",
    "IT_SARD",
)
ITALY = "IT"
NEIGHBOURS: tuple[str, ...] = ("ES", "FR", "DE_LU", "AT", "CH", "SI", "GR")


@dataclass(frozen=True)
class EntsoeDataset:
    name: str
    areas: tuple[str, ...]


ENTSOE_DATASETS: tuple[EntsoeDataset, ...] = (
    EntsoeDataset("day_ahead_prices", ITALIAN_ZONES + NEIGHBOURS),
    EntsoeDataset("load", (ITALY, *ITALIAN_ZONES, *NEIGHBOURS)),
    EntsoeDataset("generation", (ITALY, *ITALIAN_ZONES, *NEIGHBOURS)),
)

# ENTSO-E allows 400 requests/min per token. Download threads and a rate guard that keeps the
# pipeline well under that limit (retries and multi-request queries count as requests).
ENTSOE_WORKERS = 12
ENTSOE_MAX_REQUESTS_PER_MIN = 200

# Source URLs. The World Bank file name carries a document id that may change when the
# Pink Sheet is republished; the connector fails loudly if the download is not an XLSX.
WORLD_BANK_CMO_MONTHLY_URL = (
    "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/"
    "related/CMO-Historical-Data-Monthly.xlsx"
)
ECB_USD_EUR_URL = (
    "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A"
    "?format=csvdata&startPeriod={start}"
)
EEX_AUCTIONS_YEAR_URL = (
    "https://public.eex-group.com/eex/eua-auction-report/"
    "emission-spot-primary-market-auction-report-{year}-data.xlsx"
)
EEX_AUCTIONS_ARCHIVE_URL = (
    "https://www.eex.com/fileadmin/EEX/Downloads/Markets/Environmentals/"
    "EUA_Emission_Spot_Primary_Market_Auction_Report/Archive_Reports/"
    "emission-spot-primary-market-auction-report-2012-2025-data.zip"
)
EEX_NGP_TTF_URL = "https://gasandregistry.eex.com/Gas/NGP/TTF_NGP_60_Days.csv"

# Validation thresholds (plausibility bounds, not market rules).
PRICE_RANGE = (-500.0, 5000.0)  # EUR/MWh
# France's winter load can exceed 90 GW; the bound leaves room above the largest area.
LOAD_RANGE_MW = (0.0, 120_000.0)
GENERATION_RANGE_MW = (0.0, 120_000.0)
# Values outside these bounds are discarded as missing (see cleaning.py) and logged.
VALUE_RANGES: dict[str, tuple[float, float]] = {
    "day_ahead_prices": PRICE_RANGE,
    "load": LOAD_RANGE_MW,
    "generation": GENERATION_RANGE_MW,
}
# Missing data never stops the pipeline; above this share the completeness warning flags it.
MISSING_HIGH_SHARE = 0.01
ZONAL_LOAD_TOLERANCE = 0.03  # median relative gap between sum of zones and Italy
GAS_CROSS_CHECK_TOLERANCE = 0.10  # relative gap between monthly averages of two gas sources

MWH_PER_MMBTU = 0.293071

# Generation types every area is expected to report each month (check_main_type_coverage).
MAIN_GENERATION_TYPES: tuple[str, ...] = ("Solar", "Fossil Gas", "Wind Onshore")
MAIN_TYPE_MIN_COVERAGE = 0.95  # share of the month's area timestamps a main type must cover
# Local hours (inclusive) over which a type's coverage is measured; other types use all hours.
# Some areas (e.g. IT_SARD) omit zero-valued night-time solar points, so solar counts at midday.
MAIN_TYPE_HOURS: dict[str, tuple[int, int]] = {"Solar": (10, 15)}
# (area, production type) pairs exempt from the main-type check, with the documented reason.
MAIN_TYPE_EXEMPTIONS: dict[tuple[str, str], str] = {
    ("IT_SARD", "Fossil Gas"): "Sardinia has almost no gas-fired plants",
}
