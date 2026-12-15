"""World map of commitment level per country.

Large countries are filled (choropleth); small states and territories, invisible at world
scale, are drawn as markers at their centroid with the same colour key.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from cpd_intel.scoring.scorer import NO_CPD
from cpd_intel.viz.theme import (
    AXIS,
    LAND,
    LEVEL_COLORS,
    LEVEL_ORDER,
    OCEAN,
    OUTLINE_NO_CPD,
    SURFACE,
    WHITE,
    base_layout,
)


def _hover(df: pd.DataFrame, labels: dict[str, str]) -> list[str]:
    out = []
    for r in df.itertuples():
        outcomes = ", ".join(labels.get(o, o) for o in r.outcomes) or "none"
        cpd = f"{r.symbol or 'CPD'} ({r.period})" if isinstance(r.period, str) else "no current CPD"
        out.append(
            f"<b>{r.name}</b><br>{r.region}<br>{cpd}<br>Commitment: <b>{r.level_label}</b>"
            f"<br>Outcomes: {outcomes}<extra></extra>"
        )
    return out


def commitment_map(
    scores: pd.DataFrame,
    title: str | None,
    outcome_labels: dict[str, str] | None = None,
    height: int = 560,
    fit: bool = False,
) -> go.Figure:
    """`fit` zooms to the countries in `scores` (used when the view is one region)."""
    labels = outcome_labels or {}
    fig = go.Figure()
    for level in LEVEL_ORDER:
        sub = scores[scores["level_label"] == level]
        if sub.empty:
            continue
        big, small = sub[~sub["small_state"].astype(bool)], sub[sub["small_state"].astype(bool)]
        color = LEVEL_COLORS[level]
        count = len(sub)
        if not big.empty:
            fig.add_trace(
                go.Choropleth(
                    locations=big["iso3"],
                    z=[1] * len(big),
                    locationmode="ISO-3",
                    colorscale=[[0, color], [1, color]],
                    showscale=False,
                    marker_line_color=OUTLINE_NO_CPD if level == NO_CPD else SURFACE,
                    marker_line_width=0.8 if level == NO_CPD else 0.6,
                    name=f"{level} ({count})",
                    legendgroup=level,
                    showlegend=True,
                    hovertemplate=_hover(big, labels),
                )
            )
        if not small.empty:
            fig.add_trace(
                go.Scattergeo(
                    locations=small["iso3"],
                    locationmode="ISO-3",
                    mode="markers",
                    marker={"size": 9, "color": color, "line": {"color": WHITE, "width": 1.5}},
                    name=f"{level} ({count})",
                    legendgroup=level,
                    showlegend=big.empty,
                    hovertemplate=_hover(small, labels),
                )
            )
    fig.update_geos(
        projection_type="natural earth",
        showframe=False,
        showcoastlines=False,
        showcountries=True,
        countrycolor=SURFACE,
        countrywidth=0.5,
        showland=True,
        landcolor=LAND,
        showocean=True,
        oceancolor=OCEAN,
        showlakes=True,
        lakecolor=OCEAN,
        bgcolor=SURFACE,
        lataxis={
            "range": [-58, 85],
            "showgrid": True,
            "gridcolor": AXIS,
            "gridwidth": 0.4,
            "dtick": 30,
        },
        lonaxis={"showgrid": True, "gridcolor": AXIS, "gridwidth": 0.4, "dtick": 30},
        subunitcolor=AXIS,
    )
    if fit and not scores.empty:
        fig.update_geos(fitbounds="locations", lataxis_range=None)
    fig.update_layout(**base_layout(title, height=height))
    return fig
