"""Aggregate findings into document and country commitment scores.

Score = highest commitment level found for (document, theme). When several sources have
analysed a document, the most trusted wins: LLM > rule > manual by default (configurable).
A document analysed with no findings scores 0 ("Not mentioned"); never analysed is NaN.
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from cpd_intel.domain import CommitmentLevel, FindingSource
from cpd_intel.storage import Repository

SOURCE_PRIORITY: tuple[FindingSource, ...] = (
    FindingSource.LLM,
    FindingSource.RULE,
    FindingSource.MANUAL,
)
NO_CPD = "No current CPD"
NOT_SCREENED = "Not screened"


def _label(level: float | None) -> str:
    if level is None or pd.isna(level):
        return NOT_SCREENED
    return CommitmentLevel(int(level)).label


def document_scores(
    repo: Repository, theme_id: str, sources: Sequence[FindingSource] = SOURCE_PRIORITY
) -> pd.DataFrame:
    runs = repo.runs_frame(theme_id)
    findings = repo.findings_frame(theme_id)
    rank = {s.value: i for i, s in enumerate(sources)}
    runs = runs[runs["source"].isin(rank)]
    if runs.empty:
        return pd.DataFrame(
            columns=[
                "doc_id",
                "source",
                "level",
                "outcomes",
                "support_types",
                "quote",
                "n_findings",
            ]
        )
    runs = runs.assign(_rank=runs["source"].map(rank)).sort_values("_rank")
    chosen = runs.drop_duplicates("doc_id")[["doc_id", "source"]]

    rows = []
    for doc_id, source in chosen.itertuples(index=False):
        f = findings[(findings["doc_id"] == doc_id) & (findings["source"] == source)]
        f = f.sort_values(["level", "confidence"], ascending=False)
        positive = f[f["level"] > 0]
        rows.append(
            {
                "doc_id": doc_id,
                "source": source,
                "level": int(f["level"].max()) if not f.empty else 0,
                "outcomes": sorted({o for o in positive["outcome_id"].dropna()}),
                "support_types": sorted({s for lst in positive["support_types"] for s in lst}),
                "quote": positive["quote"].iloc[0] if not positive.empty else "",
                "n_findings": len(positive),
            }
        )
    return pd.DataFrame(rows)


def country_scores(
    repo: Repository,
    theme_id: str,
    sources: Sequence[FindingSource] = SOURCE_PRIORITY,
    current_only: bool = True,
) -> pd.DataFrame:
    """One row per country (current CPD) or per country and CPD cycle (``current_only=False``)."""
    countries = repo.frame("SELECT iso3, name, region, small_state FROM countries")
    docs = repo.frame(
        """SELECT dc.iso3, d.doc_id, d.symbol, d.period, d.start_year, d.end_year, d.status, d.url
           FROM document_countries dc JOIN documents d USING (doc_id)"""
    )
    if current_only and not docs.empty:
        docs = (
            docs.assign(_draft=docs["status"].eq("draft"))
            .sort_values(
                ["iso3", "end_year", "_draft"], ascending=[True, False, True], na_position="last"
            )
            .drop_duplicates("iso3")
            .drop(columns="_draft")
        )
    merged = countries.merge(docs, on="iso3", how="left")
    scores = document_scores(repo, theme_id, sources)
    merged = merged.merge(scores, on="doc_id", how="left")
    merged["level_label"] = [
        NO_CPD if pd.isna(doc) else _label(level)
        for doc, level in zip(merged["doc_id"], merged["level"], strict=True)
    ]
    for col in ("outcomes", "support_types"):
        merged[col] = merged[col].map(lambda v: v if isinstance(v, list) else [])
    merged["quote"] = merged["quote"].fillna("")
    merged["theme_id"] = theme_id
    return merged.sort_values(["region", "name", "end_year"]).reset_index(drop=True)
