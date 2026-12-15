"""Import the team's manually reviewed screening (master sheet) as MANUAL findings.

This makes the dashboard usable before any PDF is processed, and gives the automated
pipeline a reference set to be evaluated against.
"""

from __future__ import annotations

import logging
import re

from cpd_intel.codebook import Codebook
from cpd_intel.domain import CommitmentLevel, Finding, FindingSource
from cpd_intel.registry.master_sheet import MasterSheetRow
from cpd_intel.registry.registry import make_doc_id, parse_symbol
from cpd_intel.search import KeywordMatcher, normalize

log = logging.getLogger(__name__)
_NO_INDICATOR = re.compile(r"\bno (crvs |dedicated )?indicators?\b|not tied to (an|any) indicator")


def level_from_sheet(mentioned: str | None, reference: str | None) -> CommitmentLevel | None:
    """Map the sheet's 'Is CRVS mentioned' value (+ reference text) to a commitment level."""
    m = (mentioned or "").strip().lower()
    ref = normalize(reference or "")
    if m.startswith("yes") and "explicit" in m:
        has_indicator = "indicator" in ref and not _NO_INDICATOR.search(ref)
        return CommitmentLevel.INDICATOR if has_indicator else CommitmentLevel.ACTIVITY
    if m.startswith("yes"):
        return CommitmentLevel.BACKGROUND
    if m == "no":
        return CommitmentLevel.NONE
    return None  # 'To verify', 'Not applicable', empty: not screened


def findings_from_sheet(
    rows: list[MasterSheetRow], codebook: Codebook, theme_id: str, known_doc_ids: set[str]
) -> dict[str, list[Finding]]:
    matcher = KeywordMatcher(codebook, [theme_id])
    out: dict[str, list[Finding]] = {}
    for row in rows:
        if not row.url:
            continue
        doc_id = make_doc_id(row.url, parse_symbol(row.url))
        if doc_id not in known_doc_ids:
            continue
        level = level_from_sheet(row.crvs_mentioned, row.crvs_reference)
        if level is None:
            continue
        finding = Finding(
            doc_id=doc_id,
            theme_id=theme_id,
            outcome_id=None if level is CommitmentLevel.NONE else "crvs_system",
            level=level,
            source=FindingSource.MANUAL,
            support_types=matcher.support_types(normalize(row.crvs_summary or "")) if level else (),
            quote=(row.crvs_summary or "")[:600],
            rationale=(row.crvs_reference or "")[:400],
            confidence=1.0,
            codebook_version=codebook.version,
        )
        bucket = out.setdefault(doc_id, [])
        # Multi country documents appear once per country; keep the strongest reading.
        if not bucket or finding.level > bucket[0].level:
            out[doc_id] = [finding]
    return out
