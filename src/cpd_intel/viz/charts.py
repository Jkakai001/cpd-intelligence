"""Supporting charts: commitment by region, outcomes and support types, cycle comparison."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from cpd_intel.scoring.scorer import NO_CPD
from cpd_intel.viz.theme import (
    AXIS,
    GRID,
    INK_2,
    LEVEL_COLORS,
    LEVEL_ORDER,
    MUTED,
    OUTLINE_NO_CPD,
    SERIES_1,
    SURFACE,
    base_layout,
)

_AXIS = {"gridcolor": GRID, "linecolor": AXIS, "zeroline": False, "tickfont": {"color": MUTED}}
_BOTTOM_LEGEND = {
    "orientation": "h",
    "x": 0,
    "y": -0.12,
    "yanchor": "top",
    "traceorder": "normal",
    "font": {"color": INK_2},
}


def region_level_bar(scores: pd.DataFrame, title: str | None) -> go.Figure:
    table = (
        scores.groupby(["region", "level_label"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=[c for c in LEVEL_ORDER if c in set(scores["level_label"])], fill_value=0)
    )
    table = table.loc[table.sum(axis=1).sort_values().index]
    fig = go.Figure()
    for level in table.columns:
        fig.add_trace(
            go.Bar(
                y=table.index,
                x=table[level],
                orientation="h",
                name=level,
                marker={
                    "color": LEVEL_COLORS[level],
                    "line": {
                        "color": OUTLINE_NO_CPD if level == NO_CPD else SURFACE,
                        "width": 1 if level == NO_CPD else 2,
                    },
                },
                hovertemplate="%{y}<br>" + level + ": <b>%{x}</b> countries<extra></extra>",
            )
        )
    layout = base_layout(title, height=400)
    layout["legend"] = _BOTTOM_LEGEND
    layout["margin"] = {**layout["margin"], "b": 96}
    fig.update_layout(**layout, barmode="stack", bargap=0.35)
    fig.update_xaxes(**_AXIS)
    fig.update_yaxes(**{**_AXIS, "tickfont": {"color": INK_2}})
    return fig


def _count_bar(counts: pd.Series, title: str | None, noun: str) -> go.Figure:
    counts = counts.sort_values()
    fig = go.Figure(
        go.Bar(
            y=counts.index,
            x=counts.values,
            orientation="h",
            marker={"color": SERIES_1},
            text=counts.values,
            textposition="outside",
            textfont={"color": INK_2},
            hovertemplate="%{y}: <b>%{x}</b> " + noun + "<extra></extra>",
        )
    )
    fig.update_layout(
        **base_layout(title, height=max(260, 34 * len(counts) + 90)), showlegend=False, bargap=0.35
    )
    fig.update_xaxes(range=[0, max(1, counts.max()) * 1.15], **_AXIS)
    fig.update_yaxes(**{**_AXIS, "tickfont": {"color": INK_2}})
    return fig


def outcome_bar(scores: pd.DataFrame, labels: dict[str, str], title: str | None) -> go.Figure:
    exploded = scores.explode("outcomes").dropna(subset=["outcomes"])
    counts = exploded["outcomes"].map(lambda o: labels.get(o, o)).value_counts()
    return _count_bar(counts, title, "countries")


def support_bar(scores: pd.DataFrame, labels: dict[str, str], title: str | None) -> go.Figure:
    exploded = (
        scores[scores["level"].fillna(0) >= 2]
        .explode("support_types")
        .dropna(subset=["support_types"])
    )
    counts = exploded["support_types"].map(lambda s: labels.get(s, s)).value_counts()
    return _count_bar(counts, title, "countries")


def cycle_comparison_chart(all_cycles: pd.DataFrame, title: str | None) -> go.Figure:
    """Countries per commitment level, by CPD start year (the multi cycle, ten year view)."""
    df = all_cycles.dropna(subset=["start_year", "level"]).copy()
    df["start_year"] = df["start_year"].astype(int)
    table = (
        df.groupby(["start_year", "level_label"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=[c for c in LEVEL_ORDER if c in set(df["level_label"])], fill_value=0)
    )
    fig = go.Figure()
    for level in reversed(table.columns.tolist()):
        fig.add_trace(
            go.Bar(
                x=table.index.astype(str),
                y=table[level],
                name=level,
                marker={"color": LEVEL_COLORS[level], "line": {"color": SURFACE, "width": 2}},
                hovertemplate="CPDs starting %{x}<br>" + level + ": <b>%{y}</b><extra></extra>",
            )
        )
    layout = base_layout(title, height=400)
    layout["legend"] = {**_BOTTOM_LEGEND, "traceorder": "reversed"}
    layout["margin"] = {**layout["margin"], "b": 96}
    fig.update_layout(**layout, barmode="stack", bargap=0.3)
    fig.update_xaxes(type="category", **_AXIS)
    fig.update_yaxes(**_AXIS)
    return fig
