"""Validated chart palette (dataviz reference instance, light mode) and colour maps."""

from __future__ import annotations

CATEGORICAL: tuple[str, ...] = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
)
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = CATEGORICAL

AREA_COLORS: dict[str, str] = {
    "IT": BLUE,
    "IT_NORD": ORANGE,
    "IT_CNOR": AQUA,
    "IT_CSUD": YELLOW,
    "IT_SUD": MAGENTA,
    "IT_CALA": GREEN,
    "IT_SICI": VIOLET,
    "IT_SARD": RED,
    "ES": ORANGE,
    "FR": AQUA,
    "DE_LU": YELLOW,
    "AT": MAGENTA,
    "CH": GREEN,
    "SI": VIOLET,
    "GR": RED,
}
SOURCE_COLORS: dict[str, str] = {
    "solar": YELLOW,
    "wind": AQUA,
    "hydro": BLUE,
    "gas": ORANGE,
    "other_fossil": RED,
    "battery": VIOLET,
    "load": "#191919",
}
SEQUENTIAL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
DIVERGING = ["#1757ac", "#338ced", "#9dc8f7", "#efefef", "#f3a3a3", "#ec4647", "#b52a2b"]
INK = "#191919"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
BASELINE = "#c2c2c2"
SURFACE = "#ffffff"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

AREA_LABELS: dict[str, str] = {
    "IT": "Italy",
    "IT_NORD": "North",
    "IT_CNOR": "Centre-North",
    "IT_CSUD": "Centre-South",
    "IT_SUD": "South",
    "IT_CALA": "Calabria",
    "IT_SICI": "Sicily",
    "IT_SARD": "Sardinia",
    "ES": "Spain",
    "FR": "France",
    "DE_LU": "Germany-Luxembourg",
    "AT": "Austria",
    "CH": "Switzerland",
    "SI": "Slovenia",
    "GR": "Greece",
}
