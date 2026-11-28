import pandas as pd
from components import charts, theme

ZONES = ["IT", "IT_NORD", "IT_CNOR", "IT_CSUD", "IT_SUD", "IT_CALA", "IT_SICI", "IT_SARD"]


def test_palette_slots_and_entity_colours() -> None:
    assert theme.CATEGORICAL[0] == "#257de0"
    assert len(theme.CATEGORICAL) == 8
    assert theme.AREA_COLORS["IT"] == theme.CATEGORICAL[0]
    assert theme.AREA_COLORS["ES"] == theme.CATEGORICAL[1]
    assert len({theme.AREA_COLORS[z] for z in ZONES}) == 8


def test_line_chart_has_house_style() -> None:
    df = pd.DataFrame(
        {
            "month": pd.to_datetime(["2026-01-01", "2026-02-01"] * 2),
            "area": ["IT", "IT", "ES", "ES"],
            "share": [0.7, 0.8, 0.2, 0.1],
        }
    )
    fig = charts.line(
        df,
        "month",
        "share",
        "area",
        "Gas sets Italian prices",
        "Share of hours at or above gas power cost, %",
        "Source: test",
        "Share of hours",
        colors=theme.AREA_COLORS,
        percent=True,
    )
    assert "Gas sets Italian prices" in fig.layout.title.text
    assert "Share of hours at or above gas power cost" in fig.layout.title.text
    assert any("Source: test" in a.text for a in fig.layout.annotations)
    assert fig.data[0].line.color == theme.AREA_COLORS["IT"]
    assert fig.layout.yaxis.tickformat == ".0%"
    assert "yaxis2" not in fig.layout.to_plotly_json()


def test_heatmap_uses_sequential_scale() -> None:
    hm = pd.DataFrame([[0.1, 0.9], [0.5, 0.4]], index=["2026-01", "2026-02"], columns=[0, 1])
    fig = charts.heatmap(hm, "t", "s", "src", "Share")
    assert fig.data[0].colorscale[0][1].lower() == theme.SEQUENTIAL[0].lower()


def test_hovermode_per_chart_type() -> None:
    df = pd.DataFrame({"x": ["a", "b"], "y": [1.0, 2.0]})
    assert charts.line(df, "x", "y", None, "t", "s", "src", "Y").layout.hovermode == "x unified"
    assert charts.bars(df, "x", "y", None, "t", "s", "src", "Y").layout.hovermode == "closest"
    hm = pd.DataFrame([[0.1, 0.9], [0.5, 0.4]], index=["a", "b"], columns=[0, 1])
    assert charts.heatmap(hm, "t", "s", "src", "Share").layout.hovermode == "closest"
