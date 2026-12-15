"""One HTML profile per country: every CPD cycle, its commitment level and the evidence."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pandas as pd
from jinja2 import Environment, PackageLoader, select_autoescape

from cpd_intel.codebook import Codebook
from cpd_intel.domain import CommitmentLevel, FindingSource
from cpd_intel.scoring import SOURCE_PRIORITY, country_scores
from cpd_intel.storage import Repository
from cpd_intel.viz.theme import LEVEL_COLORS

_env = Environment(
    loader=PackageLoader("cpd_intel.reports", "templates"),
    autoescape=select_autoescape(["html", "j2"]),
)


def _present(value: object) -> bool:
    return value is not None and not (isinstance(value, float) and pd.isna(value)) and value != ""


def _location(row: object) -> str:
    parts = []
    section = getattr(row, "section", None)
    if _present(section) and section != "unknown":
        parts.append(str(section).replace("_", " "))
    if _present(getattr(row, "output_label", None)):
        parts.append(str(row.output_label))  # type: ignore[attr-defined]
    if _present(getattr(row, "paragraph_number", None)):
        parts.append(f"para {row.paragraph_number}")  # type: ignore[attr-defined]
    if _present(getattr(row, "page", None)):
        parts.append(f"p.{int(row.page)}")  # type: ignore[attr-defined]
    return " · ".join(parts)


def render_profiles(
    repo: Repository,
    codebook: Codebook,
    theme_id: str,
    out_dir: Path,
    sources: Sequence[FindingSource] = SOURCE_PRIORITY,
    iso3: Sequence[str] | None = None,
) -> list[Path]:
    theme = codebook.theme(theme_id)
    cycles = country_scores(repo, theme_id, sources, current_only=False)
    findings = repo.findings_frame(theme_id)
    outcome_labels = {o.id: o.label for o in theme.outcomes}
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for code, group in cycles.groupby("iso3"):
        if iso3 and code not in iso3:
            continue
        first = group.iloc[0]
        items = []
        for c in group.sort_values("end_year", ascending=False).itertuples():
            f = findings[(findings["doc_id"] == c.doc_id) & (findings["source"] == c.source)]
            f = f[f["level"] > 0].sort_values("level", ascending=False)
            items.append(
                {
                    **{
                        k: getattr(c, k)
                        for k in ("symbol", "period", "url", "level_label", "source")
                    },
                    "findings": [
                        {
                            "outcome": outcome_labels.get(r.outcome_id, r.outcome_id or ""),
                            "level": CommitmentLevel(int(r.level)).label,
                            "where": _location(r),
                            "quote": r.quote,
                        }
                        for r in f.itertuples()
                    ],
                }
                if pd.notna(c.doc_id)
                else None
            )
        html = _env.get_template("profile.html.j2").render(
            country={"name": first["name"], "region": first["region"]},
            theme=theme,
            cycles=[i for i in items if i],
            level_colors=LEVEL_COLORS,
            generated=date.today().isoformat(),
            codebook_version=codebook.version,
        )
        path = out_dir / f"{code}_{theme_id}.html"
        path.write_text(html, encoding="utf-8")
        written.append(path)
    return written
