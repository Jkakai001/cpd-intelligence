"""Deterministic, exhaustive multilingual keyword search over paragraphs.

This is the recall layer: every paragraph of every document is checked against every
codebook term, so a yes/no answer per theme is complete and auditable.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from cpd_intel.codebook import Codebook
from cpd_intel.domain import KeywordHit, Paragraph
from cpd_intel.search.normalize import normalize, term_to_pattern


@dataclass(frozen=True)
class _CompiledTerm:
    term: str
    regex: re.Pattern[str]


def _compile(terms: Iterable[str]) -> tuple[_CompiledTerm, ...]:
    return tuple(_CompiledTerm(t, re.compile(term_to_pattern(t))) for t in terms)


class KeywordMatcher:
    def __init__(self, codebook: Codebook, theme_ids: Iterable[str] | None = None) -> None:
        wanted = set(theme_ids) if theme_ids else None
        self.codebook = codebook
        self._outcomes: list[tuple[str, str, tuple[_CompiledTerm, ...]]] = [
            (theme.id, outcome.id, _compile(outcome.terms.all_terms()))
            for theme in codebook.themes
            if wanted is None or theme.id in wanted
            for outcome in theme.outcomes
        ]
        if wanted and not self._outcomes:
            raise ValueError(f"No codebook themes match {sorted(wanted)}")
        self._support = [(s.id, _compile(s.terms.all_terms())) for s in codebook.support_types]
        self._exclusions = _compile(codebook.exclusions)

    def support_types(self, normalized_text: str) -> tuple[str, ...]:
        return tuple(
            sid
            for sid, terms in self._support
            if any(t.regex.search(normalized_text) for t in terms)
        )

    def _excluded_spans(self, normalized_text: str) -> list[tuple[int, int]]:
        return [m.span() for t in self._exclusions for m in t.regex.finditer(normalized_text)]

    def match_paragraph(self, paragraph: Paragraph) -> list[KeywordHit]:
        norm = normalize(paragraph.text)
        excluded = self._excluded_spans(norm)
        hits: list[KeywordHit] = []
        support: tuple[str, ...] | None = None
        for theme_id, outcome_id, terms in self._outcomes:
            matched: list[str] = []
            for term in terms:
                for m in term.regex.finditer(norm):
                    start, end = m.span()
                    if any(start < e and s < end for s, e in excluded):
                        continue
                    matched.append(term.term)
                    break
            if not matched:
                continue
            if support is None:
                support = self.support_types(norm)
            hits.append(
                KeywordHit(
                    doc_id=paragraph.doc_id,
                    theme_id=theme_id,
                    outcome_id=outcome_id,
                    terms=tuple(dict.fromkeys(matched)),
                    paragraph_index=paragraph.index,
                    page=paragraph.page,
                    paragraph_number=paragraph.number,
                    section=paragraph.section,
                    output_label=paragraph.output_label,
                    support_types=support,
                    text=paragraph.text,
                )
            )
        return hits

    def match_document(self, paragraphs: Iterable[Paragraph]) -> list[KeywordHit]:
        return [hit for p in paragraphs for hit in self.match_paragraph(p)]
