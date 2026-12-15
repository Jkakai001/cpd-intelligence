"""Domain model. Pure data: no I/O, no framework dependencies beyond pydantic."""

from __future__ import annotations

from enum import Enum, IntEnum

from pydantic import BaseModel, ConfigDict, Field


class CommitmentLevel(IntEnum):
    """How strongly a CPD commits to a theme. Ordinal, so it can be max()ed and mapped."""

    NONE = 0  # screened, not mentioned
    BACKGROUND = 1  # rationale/context mention or data source only
    ACTIVITY = 2  # planned intervention under an output
    INDICATOR = 3  # measured in the results and resources framework

    @property
    def label(self) -> str:
        return _LEVEL_LABELS[self]

    @classmethod
    def from_name(cls, name: str) -> CommitmentLevel:
        return cls[name.strip().upper()]


_LEVEL_LABELS = {
    CommitmentLevel.NONE: "Not mentioned",
    CommitmentLevel.BACKGROUND: "Background mention",
    CommitmentLevel.ACTIVITY: "Planned activity",
    CommitmentLevel.INDICATOR: "Output with indicator",
}


class Section(str, Enum):
    RATIONALE = "rationale"
    PRIORITIES = "priorities"
    MANAGEMENT = "management"
    MONITORING = "monitoring"
    RESULTS_FRAMEWORK = "results_framework"
    UNKNOWN = "unknown"


class DocumentStatus(str, Enum):
    FINAL = "final"
    DRAFT = "draft"
    EXTENSION = "extension"
    UNKNOWN = "unknown"


class FindingSource(str, Enum):
    MANUAL = "manual"  # imported from the reviewed master sheet
    RULE = "rule"  # deterministic keyword + section rules
    LLM = "llm"  # language model classification of a keyword hit


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Country(_Model):
    name: str
    iso3: str = Field(min_length=3, max_length=3)
    region: str
    small_state: bool = False


class CPDDocument(_Model):
    doc_id: str
    url: str
    symbol: str | None = None
    period: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    status: DocumentStatus = DocumentStatus.UNKNOWN
    language: str = "en"
    countries: tuple[str, ...] = ()  # ISO3 codes covered (multi country programmes have many)


class Paragraph(_Model):
    doc_id: str
    index: int  # position in the document, 0 based
    page: int  # 1 based
    number: str | None = None  # printed paragraph number, e.g. "17"
    section: Section = Section.UNKNOWN
    output_label: str | None = None  # e.g. "Output 3"
    text: str


class KeywordHit(_Model):
    doc_id: str
    theme_id: str
    outcome_id: str
    terms: tuple[str, ...]
    paragraph_index: int
    page: int
    paragraph_number: str | None
    section: Section
    output_label: str | None
    support_types: tuple[str, ...] = ()
    text: str


class Finding(_Model):
    doc_id: str
    theme_id: str
    outcome_id: str | None  # None only for manual "screened, nothing found" rows
    level: CommitmentLevel
    source: FindingSource
    support_types: tuple[str, ...] = ()
    quote: str = ""
    page: int | None = None
    paragraph_index: int | None = None
    paragraph_number: str | None = None
    section: Section = Section.UNKNOWN
    output_label: str | None = None
    rationale: str = ""
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    codebook_version: str = ""
    model: str | None = None
