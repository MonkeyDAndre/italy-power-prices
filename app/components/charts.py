"""Plotly figures in the house style: message title, metric subtitle, source line."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import theme

TOP_MARGIN_PX = 110  # room for the two-line title plus a gap above the plot
# Source note below the x axis: under the tick labels, or under the axis title when there is one.
SOURCE_SHIFT_PX = 32
SOURCE_SHIFT_TITLED_PX = 56
BOTTOM_MARGIN_TITLED_PX = 90


def ordered_groups(df: pd.DataFrame, column: str | None) -> list[tuple[object, pd.DataFrame]]:
    """Groups of `df` by `column`, areas in house order (Italy first), other keys as found."""
    if column is None:
        return [(None, df)]
    order = {a: i for i, a in enumerate(theme.AREA_LABELS)}
    groups = list(df.groupby(column, sort=False))
    return sorted(groups, key=lambda g: order.get(str(g[0]), len(order)))


def show_chart(fig: go.Figure, df: pd.DataFrame, name: str) -> None:
    """Render a chart followed by its data table and CSV download (`name` must be unique)."""
    st.plotly_chart(fig, width="stretch")
    with st.expander("Data"):
        st.dataframe(df, hide_index=True, width="stretch")
        st.download_button(
            "Download CSV",
            df.to_csv(index=False).encode("utf-8"),
            file_name=f"{name}.csv",
            mime="text/csv",
            key=f"download_{name}",
        )


def finish(
    fig: go.Figure, title: str, subtitle: str, source: str, hovermode: str = "x unified"
) -> go.Figure:
    fig.update_layout(
        title={
            "text": f"<b>{title}</b><br><span style='font-size:13px;"
            f"color:{theme.INK_SECONDARY}'>{subtitle}</span>",
            "x": 0,
            "xanchor": "left",
            "yref": "container",
            "y": 1,
            "yanchor": "top",
            "pad": {"t": 12},
        },
        font={"family": theme.FONT, "color": theme.INK, "size": 13},
        paper_bgcolor=theme.SURFACE,
        plot_bgcolor=theme.SURFACE,
        # vertical legend right of the plot, clear of the title; Plotly widens the right
        # margin to fit it however many series there are
        legend={
            "orientation": "v",
            "xanchor": "left",
            "x": 1.01,
            "yanchor": "top",
            "y": 1,
            "title": None,
        },
        hovermode=hovermode,
        margin={"l": 10, "r": 10, "t": TOP_MARGIN_PX, "b": 70},
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=theme.BASELINE,
        ticks="outside",
        tickcolor=theme.BASELINE,
        automargin=True,
    )
    fig.update_yaxes(
        gridcolor=theme.GRID, zeroline=False, linecolor=theme.BASELINE, automargin=True
    )
    fig.add_annotation(
        text=source,
        xref="paper",
        yref="paper",
        x=0,
        y=0,
        yanchor="top",
        yshift=-SOURCE_SHIFT_PX,
        showarrow=False,
        xanchor="left",
        font={"size": 11, "color": theme.INK_SECONDARY},
        name="source",
    )
    return fig


def set_x_title(fig: go.Figure, title: str, **axis: object) -> go.Figure:
    """Give the x axis a title and move the source note below it, so the two never overlap."""
    fig.update_xaxes(title=title, **axis)
    fig.update_annotations(selector={"name": "source"}, yshift=-SOURCE_SHIFT_TITLED_PX)
    fig.update_layout(margin={"b": BOTTOM_MARGIN_TITLED_PX})
    return fig


def line(  # noqa: PLR0917
    df: pd.DataFrame,
    x: str,
    y: str,
    color: str | None,
    title: str,
    subtitle: str,
    source: str,
    y_title: str,
    colors: dict[str, str] | None = None,
    percent: bool = False,
) -> go.Figure:
    fig = go.Figure()
    groups = ordered_groups(df, color)
    for key, part in groups:
        name = theme.AREA_LABELS.get(str(key), str(key)) if key is not None else y_title
        fig.add_trace(
            go.Scatter(
                x=part[x],
                y=part[y],
                mode="lines+markers" if len(part) == 1 else "lines",
                name=name,
                line={"width": 2, "color": (colors or {}).get(str(key), theme.CATEGORICAL[0])},
                hovertemplate="%{y:.1%}" if percent else "%{y:,.1f}",
            )
        )
    fig.update_yaxes(title=y_title, tickformat=".0%" if percent else None)
    return finish(fig, title, subtitle, source)


def bars(  # noqa: PLR0917
    df: pd.DataFrame,
    x: str,
    y: str,
    color: str | None,
    title: str,
    subtitle: str,
    source: str,
    y_title: str,
    colors: dict[str, str] | None = None,
    barmode: str = "group",
) -> go.Figure:
    fig = go.Figure()
    groups = ordered_groups(df, color)
    for key, part in groups:
        name = theme.AREA_LABELS.get(str(key), str(key)) if key is not None else y_title
        fig.add_trace(
            go.Bar(
                x=part[x],
                y=part[y],
                name=name,
                marker={
                    "color": (colors or {}).get(str(key), theme.CATEGORICAL[0]),
                    "line": {"width": 0},
                },
                hovertemplate="%{y:,.1f}",
            )
        )
    fig.update_layout(barmode=barmode, bargap=0.25, bargroupgap=0.05)
    fig.update_yaxes(title=y_title)
    return finish(fig, title, subtitle, source, hovermode="closest")


def heatmap(  # noqa: PLR0917
    df: pd.DataFrame,
    title: str,
    subtitle: str,
    source: str,
    z_title: str,
    percent: bool = True,
) -> go.Figure:
    steps = theme.SEQUENTIAL
    scale = [[i / (len(steps) - 1), c] for i, c in enumerate(steps)]
    fig = go.Figure(
        go.Heatmap(
            z=df.to_numpy(),
            x=[str(c) for c in df.columns],
            y=[str(i) for i in df.index],
            colorscale=scale,
            colorbar={"title": z_title, "tickformat": ".0%" if percent else None},
            hovertemplate="%{y} · hour %{x}: %{z:.0%}<extra></extra>" if percent else None,
            xgap=2,
            ygap=2,
        )
    )
    return finish(fig, title, subtitle, source, hovermode="closest")
