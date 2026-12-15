"""Self contained HTML dashboard (the donor pack): branded header, tabbed views, map with a
summary panel, supporting charts, country evidence, a searchable table and method notes.

Everything is inlined (plotly.js, world boundaries, logo) so the file opens offline and can be
emailed as is. Figures are passed to the page as JSON and drawn when their tab is first opened;
the theme toggle recolours them using the light -> dark map in `theme.DARK`.
"""

from __future__ import annotations

import json
import re
from datetime import date
from importlib import resources
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from jinja2 import Environment, PackageLoader, select_autoescape
from plotly.offline import get_plotlyjs

from cpd_intel.codebook import Codebook
from cpd_intel.domain import CommitmentLevel
from cpd_intel.viz import theme as T
from cpd_intel.viz.charts import cycle_comparison_chart, outcome_bar, region_level_bar, support_bar
from cpd_intel.viz.maps import commitment_map
from cpd_intel.viz.theme import DARK, LEVEL_COLORS, LEVEL_ORDER, UN_MAP_DISCLAIMER, logo_data_uri

AFRICA = ("West & Central Africa", "East & Southern Africa")

_env = Environment(
    loader=PackageLoader("cpd_intel.reports", "templates"),
    autoescape=select_autoescape(["html", "j2"]),
)


def geo_assets_script() -> str:
    """Inline the world boundaries so maps render offline (plotly.js otherwise fetches them
    from a CDN when the page opens). Boundaries: sane-topojson (Natural Earth / UN), MIT."""
    topo = (
        resources.files("cpd_intel.viz.assets")
        .joinpath("world_110m.json")
        .read_text(encoding="utf-8")
    )
    return (
        "<script>window.PlotlyGeoAssets = window.PlotlyGeoAssets || {topojson: {}};"
        f"window.PlotlyGeoAssets.topojson['world_110m'] = {topo};</script>"
    )


def _script_json(obj: object) -> str:
    """JSON safe to inline in a <script> element (CPD quotes may contain '</')."""
    return json.dumps(obj).replace("</", "<\\/")


def css_tokens() -> dict[str, tuple[str, str]]:
    """CSS custom properties (light, dark) from the Python palette: one source of truth."""
    base = {
        "bg": T.PAGE,
        "surface": T.SURFACE,
        "ink": T.INK,
        "ink2": T.INK_2,
        "muted": T.MUTED,
        "line": T.GRID,
        "axis": T.AXIS,
        "accent": T.SERIES_1,
    }
    tokens = {k: (v, DARK[v]) for k, v in base.items()}
    for i, level in enumerate(LEVEL_ORDER):
        tokens[f"lv{i}"] = (LEVEL_COLORS[level], DARK[LEVEL_COLORS[level]])
    return tokens


def _pct(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}%" if whole else "–"


def headline(scores: pd.DataFrame) -> list[dict]:
    lvl = scores["level"].fillna(-1)
    mapped = len(scores)
    with_cpd = int(scores["doc_id"].notna().sum())
    committing = int((lvl >= CommitmentLevel.ACTIVITY).sum())
    indicator = int((lvl >= CommitmentLevel.INDICATOR).sum())
    return [
        {"value": mapped, "label": "Countries and territories", "sub": "in the mapping"},
        {
            "value": with_cpd,
            "label": "With a current CPD",
            "sub": f"{_pct(with_cpd, mapped)} of those mapped",
        },
        {
            "value": committing,
            "label": "Committing to the theme",
            "sub": f"{_pct(committing, with_cpd)} of CPDs (activity or indicator)",
        },
        {
            "value": indicator,
            "label": "Measured with an indicator",
            "sub": f"{_pct(indicator, committing)} of committing CPDs",
        },
    ]


def level_summary(scores: pd.DataFrame) -> list[dict]:
    """Countries per commitment level, strongest first, for the map legend and side panel."""
    counts = scores["level_label"].value_counts()
    total = int(counts.sum()) or 1
    return [
        {
            "label": level,
            "color": f"var(--lv{LEVEL_ORDER.index(level)})",
            "count": int(counts.get(level, 0)),
            "share": round(100 * int(counts.get(level, 0)) / total, 1),
        }
        for level in LEVEL_ORDER
        if counts.get(level, 0)
    ]


def _figure(fig_id: str, fig: go.Figure, title: str, desc: str, *, legend: bool = True) -> dict:
    """Chart titles move into the card header (HTML), so the plot area starts at the top."""
    fig.update_layout(
        title={"text": ""},
        margin={**fig.layout.margin.to_plotly_json(), "t": 8},
        showlegend=legend,
    )
    return {
        "id": fig_id,
        "title": title,
        "desc": desc,
        "height": int(fig.layout.height or 450),
        "spec": json.loads(fig.to_json()),
    }


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def region_views(scores: pd.DataFrame) -> list[dict]:
    """Choices for the region dropdown: everything, Africa as a whole, then each UNFPA region."""
    present = sorted(scores["region"].dropna().unique())
    views: list[dict] = [{"key": "all", "label": "All regions", "regions": present}]
    africa = [r for r in AFRICA if r in present]
    if len(africa) > 1:
        views.append({"key": "africa", "label": "Africa (both regions)", "regions": africa})
    views += [{"key": _slug(r), "label": r, "regions": [r]} for r in present]
    return views


def _view_figures(
    key: str,
    label: str,
    current: pd.DataFrame,
    all_cycles: pd.DataFrame | None,
    short: str,
    outcome_labels: dict[str, str],
    support_labels: dict[str, str],
) -> dict[str, dict]:
    where = "" if key == "all" else f" · {label}"
    figs = {
        "map": _figure(
            "map",
            commitment_map(current, None, outcome_labels, height=520, fit=key != "all"),
            f"{short} commitment in current UNFPA country programmes{where}",
            "Strongest commitment found in each country's current CPD. Small states are shown "
            "as dots. Hover for the document, period and outcomes.",
            legend=False,
        ),
        "support": _figure(
            "support",
            support_bar(current, support_labels, None),
            "How countries are supported",
            "Support types named in CPDs that commit to the theme (activity or indicator).",
            legend=False,
        ),
    }
    # One bar per region is only useful when the view spans several regions.
    if current["region"].nunique() > 1:
        figs["region"] = _figure(
            "region",
            region_level_bar(current, None),
            "Commitment by region",
            "Countries and territories in each UNFPA region, by strongest commitment level.",
        )
    # Manual evidence has no outcome granularity; only chart outcomes when there is a breakdown.
    if current["outcomes"].explode().dropna().nunique() > 1:
        figs["outcomes"] = _figure(
            "outcomes",
            outcome_bar(current, outcome_labels, None),
            f"{short} outcomes referenced",
            "Countries whose CPD references each outcome.",
            legend=False,
        )
    if (
        all_cycles is not None
        and not all_cycles.empty
        and all_cycles["doc_id"].nunique() > current["doc_id"].nunique()
    ):
        figs["cycles"] = _figure(
            "cycles",
            cycle_comparison_chart(all_cycles, None),
            "Commitment across CPD cycles",
            "CPDs by start year and commitment level, covering current and earlier cycles.",
        )
    return figs


def build_dashboard(
    current: pd.DataFrame,
    codebook: Codebook,
    theme_id: str,
    out_path: Path,
    all_cycles: pd.DataFrame | None = None,
    highlights: int = 12,
) -> Path:
    theme = codebook.theme(theme_id)
    outcome_labels = {o.id: o.label for o in theme.outcomes}
    support_labels = {s.id: s.label for s in codebook.support_types}
    short = theme.label.split("(")[-1].rstrip(")") if "(" in theme.label else theme.label

    def records(df: pd.DataFrame) -> list[dict]:
        return df.astype(object).where(df.notna(), None).to_dict("records")

    views = region_views(current)
    figures: dict[str, dict[str, dict]] = {}
    for v in views:
        sub = current[current["region"].isin(v["regions"])]
        cyc = None if all_cycles is None else all_cycles[all_cycles["region"].isin(v["regions"])]
        figures[v["key"]] = _view_figures(
            v["key"], v["label"], sub, cyc, short, outcome_labels, support_labels
        )
        top = (
            sub[sub["level"].fillna(0) >= CommitmentLevel.ACTIVITY]
            .sort_values(["level", "n_findings"], ascending=False)
            .head(highlights)
        )
        v.update(kpis=headline(sub), levels=level_summary(sub), highlights=records(top), n=len(sub))
    # Cards in the page: the union of charts across views, in a fixed order.
    order = ["region", "support", "outcomes", "cycles"]
    chart_cards = [
        next(f[cid] for f in figures.values() if cid in f)
        for cid in order
        if any(cid in f for f in figures.values())
    ]

    table = current.assign(
        outcomes_txt=current["outcomes"].map(
            lambda v: ", ".join(outcome_labels.get(o, o) for o in v)
        ),
        support_txt=current["support_types"].map(
            lambda v: ", ".join(support_labels.get(s, s) for s in v)
        ),
    ).sort_values("name")

    html = _env.get_template("dashboard.html.j2").render(
        title=f"{short} in UNFPA country programmes",
        subtitle=f"{theme.label}: thematic mapping of current Country Programme Documents",
        theme_label=theme.label,
        theme_id=theme_id,
        generated=date.today().isoformat(),
        codebook_version=codebook.version,
        sources=sorted(current["source"].dropna().unique()),
        views=views,
        map_fig=figures["all"]["map"],
        charts=chart_cards,
        figures_json=_script_json(figures),
        views_json=_script_json(
            [{"key": v["key"], "label": v["label"], "regions": v["regions"]} for v in views]
        ),
        dark_json=_script_json(DARK),
        tokens=css_tokens(),
        rows=records(table),
        level_colors={lv: f"var(--lv{i})" for i, lv in enumerate(LEVEL_ORDER)},
        disclaimer=UN_MAP_DISCLAIMER,
        logo=logo_data_uri(),
        plotlyjs=get_plotlyjs(),
        geo_assets=geo_assets_script(),
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return out_path
