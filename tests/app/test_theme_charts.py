import pandas as pd
from components import charts, theme, titles
from streamlit.testing.v1 import AppTest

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


def test_line_draws_markers_for_single_point_series() -> None:
    df = pd.DataFrame(
        {
            "x": pd.to_datetime(["2026-01-01", "2026-02-01", "2026-01-01"]),
            "y": [1.0, 2.0, 3.0],
            "g": ["a", "a", "b"],
        }
    )
    fig = charts.line(df, "x", "y", "g", "t", "s", "src", "Y")
    modes = {t.name: t.mode for t in fig.data}
    assert modes == {"a": "lines", "b": "lines+markers"}


def test_compare_wording_follows_the_values() -> None:
    args = ("above", "below", "same")
    assert titles.compare(2.0, 1.0, *args) == "above"
    assert titles.compare(1.0, 2.0, *args) == "below"
    assert titles.compare(1.0, 1.0, *args) == "same"
    assert titles.compare(float("nan"), 1.0, *args) == "same"
    assert titles.focus_area(["ES", "IT"]) == "IT"
    assert titles.focus_area(["ES"]) == "ES"
    assert titles.focus_area(["ES", "FR"]) is None


def _show_chart_app() -> None:
    import pandas as pd  # noqa: PLC0415
    import plotly.graph_objects as go  # noqa: PLC0415
    from components import charts  # noqa: PLC0415

    frame = pd.DataFrame({"month": ["2026-01", "2026-02"], "price_eur_mwh": [1.5, 2.5]})
    charts.show_chart(go.Figure(go.Scatter(x=[1, 2], y=[1, 2])), frame, "demo")


def test_show_chart_renders_chart_expander_table_and_csv() -> None:
    at = AppTest.from_function(_show_chart_app).run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 1
    assert [e.label for e in at.expander] == ["Data"]
    assert at.dataframe[0].value["price_eur_mwh"].tolist() == [1.5, 2.5]
    buttons = at.get("download_button")
    assert len(buttons) == 1
    assert buttons[0].proto.label == "Download CSV"


def test_legend_sits_right_of_plot_clear_of_title() -> None:
    df = pd.DataFrame({"x": ["a", "b"] * 2, "y": [1.0, 2.0] * 2, "g": ["IT", "IT", "ES", "ES"]})
    layout = charts.line(df, "x", "y", "g", "t", "s", "src", "Y").layout
    assert layout.title.yref == "container"
    assert layout.title.yanchor == "top"
    assert layout.legend.orientation == "v"
    assert layout.legend.x > 1
    assert layout.margin.t == charts.TOP_MARGIN_PX


def test_source_note_moves_below_an_x_axis_title() -> None:
    df = pd.DataFrame({"x": [0, 1], "y": [1.0, 2.0], "g": ["IT", "IT"]})
    fig = charts.line(df, "x", "y", "g", "Title", "Sub", "Source: test", "MW")
    plain = next(a for a in fig.layout.annotations if a.name == "source")
    assert plain.yshift == -charts.SOURCE_SHIFT_PX
    charts.set_x_title(fig, "Local hour")
    titled = next(a for a in fig.layout.annotations if a.name == "source")
    assert fig.layout.xaxis.title.text == "Local hour"
    assert titled.yshift == -charts.SOURCE_SHIFT_TITLED_PX
    assert fig.layout.margin.b == charts.BOTTOM_MARGIN_TITLED_PX
