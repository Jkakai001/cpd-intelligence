"""Turn keyword hits into findings.

Two interchangeable strategies behind one protocol:
- ``RuleBasedClassifier``: deterministic, free, offline; level from document section.
- ``LLMClassifier``: reads the paragraph, filters false positives and grades commitment.
  Responses are cached (keyed on prompt, model and codebook version) so reruns cost nothing,
  and every quote is verified against the source paragraph to guard against fabrication.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from cpd_intel.codebook import Codebook
from cpd_intel.domain import CommitmentLevel, Finding, FindingSource, KeywordHit, Section
from cpd_intel.exceptions import LLMError
from cpd_intel.llm import prompts
from cpd_intel.llm.base import LLMClient
from cpd_intel.search.normalize import normalize, term_to_pattern
from cpd_intel.storage import Repository

log = logging.getLogger(__name__)

_SENTENCE_SPLIT = re.compile(r"(?<=[.;:])\s+(?=[A-Z(])")
MAX_QUOTE = 300


class Classifier(Protocol):
    source: FindingSource

    def classify(
        self, hit: KeywordHit, *, country_names: str = "", symbol: str | None = None
    ) -> Finding | None: ...


def evidence_quote(hit: KeywordHit) -> str:
    """Shortest sentence of the paragraph that contains a matched term."""
    patterns = [re.compile(term_to_pattern(t)) for t in hit.terms]
    sentences = _SENTENCE_SPLIT.split(hit.text) or [hit.text]
    for sentence in sentences:
        norm = normalize(sentence)
        if any(p.search(norm) for p in patterns):
            return sentence.strip()[:MAX_QUOTE]
    return hit.text[:MAX_QUOTE]


def rule_level(hit: KeywordHit) -> CommitmentLevel:
    if hit.section is Section.RESULTS_FRAMEWORK:
        return CommitmentLevel.INDICATOR
    if hit.section is Section.PRIORITIES and hit.output_label:
        return CommitmentLevel.ACTIVITY
    if hit.section is Section.PRIORITIES:
        # Programme priorities without a detected output: an activity if it reads as one.
        norm = normalize(hit.text)
        verbs = r"\b(support|strengthen|enhanc|improv|develop|promot|advocat|build|roll|digiti|expand)\w*"
        return CommitmentLevel.ACTIVITY if re.search(verbs, norm) else CommitmentLevel.BACKGROUND
    return CommitmentLevel.BACKGROUND


class RuleBasedClassifier:
    source = FindingSource.RULE

    def __init__(self, codebook: Codebook) -> None:
        self.codebook = codebook

    def classify(
        self, hit: KeywordHit, *, country_names: str = "", symbol: str | None = None
    ) -> Finding:
        return Finding(
            doc_id=hit.doc_id,
            theme_id=hit.theme_id,
            outcome_id=hit.outcome_id,
            level=rule_level(hit),
            source=self.source,
            support_types=hit.support_types,
            quote=evidence_quote(hit),
            page=hit.page,
            paragraph_index=hit.paragraph_index,
            paragraph_number=hit.paragraph_number,
            section=hit.section,
            output_label=hit.output_label,
            rationale=f"Rule: section={hit.section.value}, output={hit.output_label or 'none'}",
            confidence=0.6,
            codebook_version=self.codebook.version,
        )


class _Judgement(BaseModel):
    is_relevant: bool
    outcome_id: str
    level: str
    support_types: list[str] = Field(default_factory=list)
    quote: str = ""
    rationale: str = ""
    confidence: float = Field(default=0.5, ge=0, le=1)


class LLMClassifier:
    source = FindingSource.LLM
    TOOL = "record_cpd_finding"

    def __init__(
        self, client: LLMClient, codebook: Codebook, repository: Repository | None = None
    ) -> None:
        self.client = client
        self.codebook = codebook
        self.repository = repository
        self._fallback = RuleBasedClassifier(codebook)
        self._support_ids = [s.id for s in codebook.support_types]

    def _cache_key(self, system: str, user: str, schema: dict) -> str:
        payload = json.dumps(
            [
                self.client.model,
                prompts.PROMPT_VERSION,
                self.codebook.version,
                system,
                user,
                schema,
            ],
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _call(self, hit: KeywordHit, country_names: str, symbol: str | None) -> _Judgement:
        theme = self.codebook.theme(hit.theme_id)
        schema = prompts.output_schema(theme, self._support_ids)
        user = prompts.user_prompt(hit, self.codebook, country_names, symbol)
        key = self._cache_key(prompts.SYSTEM, user, schema)
        raw = self.repository.cache_get(key) if self.repository else None
        if raw is None:
            raw = self.client.structured(
                system=prompts.SYSTEM,
                user=user,
                tool_name=self.TOOL,
                tool_description="Record the coded finding for this paragraph.",
                schema=schema,
            )
            if self.repository:
                self.repository.cache_put(key, self.client.model, raw)
        try:
            return _Judgement.model_validate(raw)
        except ValidationError as exc:
            raise LLMError(f"Invalid model output: {exc}") from exc

    def classify(
        self, hit: KeywordHit, *, country_names: str = "", symbol: str | None = None
    ) -> Finding | None:
        try:
            j = self._call(hit, country_names, symbol)
        except LLMError as exc:
            log.warning("%s p%s: LLM failed (%s); using rule fallback", hit.doc_id, hit.page, exc)
            return self._fallback.classify(hit)
        if not j.is_relevant or j.level.upper() == "NONE":
            return None
        theme = self.codebook.theme(hit.theme_id)
        outcome_id = (
            j.outcome_id if j.outcome_id in {o.id for o in theme.outcomes} else hit.outcome_id
        )
        level = (
            CommitmentLevel.from_name(j.level)
            if j.level.upper() in CommitmentLevel.__members__
            else rule_level(hit)
        )
        quote, confidence = j.quote.strip(), j.confidence
        if not quote or normalize(quote) not in normalize(hit.text):
            log.info(
                "%s p%s: quote not found verbatim; replaced with source sentence",
                hit.doc_id,
                hit.page,
            )
            quote, confidence = evidence_quote(hit), min(confidence, 0.5)
        return Finding(
            doc_id=hit.doc_id,
            theme_id=hit.theme_id,
            outcome_id=outcome_id,
            level=level,
            source=self.source,
            support_types=tuple(s for s in j.support_types if s in self._support_ids),
            quote=quote[:MAX_QUOTE],
            page=hit.page,
            paragraph_index=hit.paragraph_index,
            paragraph_number=hit.paragraph_number,
            section=hit.section,
            output_label=hit.output_label,
            rationale=j.rationale[:400],
            confidence=confidence,
            codebook_version=self.codebook.version,
            model=self.client.model,
        )
