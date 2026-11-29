"""Plotly figures in the house style: message title, metric subtitle, source line."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import theme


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
        },
        font={"family": theme.FONT, "color": theme.INK, "size": 13},
        paper_bgcolor=theme.SURFACE,
        plot_bgcolor=theme.SURFACE,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0, "title": None},
        hovermode=hovermode,
        margin={"l": 10, "r": 10, "t": 90, "b": 70},
    )
    fig.update_xaxes(
        showgrid=False, linecolor=theme.BASELINE, ticks="outside", tickcolor=theme.BASELINE
    )
    fig.update_yaxes(gridcolor=theme.GRID, zeroline=False, linecolor=theme.BASELINE)
    fig.add_annotation(
        text=source,
        xref="paper",
        yref="paper",
        x=0,
        y=-0.22,
        showarrow=False,
        xanchor="left",
        font={"size": 11, "color": theme.INK_SECONDARY},
    )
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
    groups = df.groupby(color, sort=False) if color else [(None, df)]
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
    groups = df.groupby(color, sort=False) if color else [(None, df)]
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
