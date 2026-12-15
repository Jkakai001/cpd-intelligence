"""Retrieval over CPD paragraphs.

BM25 is the default: CPD language is formulaic and keyword heavy, BM25 needs no external
embedding service, is deterministic and fast for a few hundred documents. The
``Retriever`` protocol lets a dense or hybrid retriever replace it without other changes.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from rank_bm25 import BM25Okapi

from cpd_intel.domain import Paragraph
from cpd_intel.search.normalize import normalize

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    [
        "the",
        "of",
        "and",
        "to",
        "in",
        "a",
        "for",
        "on",
        "by",
        "with",
        "as",
        "is",
        "are",
        "be",
        "at",
        "or",
        "an",
        "from",
        "that",
        "this",
        "its",
        "will",
        "le",
        "la",
        "les",
        "de",
        "des",
        "du",
        "et",
        "en",
        "un",
        "une",
        "el",
        "los",
        "las",
        "del",
        "y",
        "para",
        "por",
    ]
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(normalize(text)) if t not in _STOP and len(t) > 1]


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    symbol: str | None
    countries: str
    iso3: tuple[str, ...]
    period: str | None
    page: int
    paragraph_number: str | None
    section: str
    output_label: str | None
    text: str

    def citation(self) -> str:
        para = f" para {self.paragraph_number}" if self.paragraph_number else ""
        return f"[{self.symbol or self.doc_id}{para}, p.{self.page}]"


@dataclass(frozen=True)
class ScoredChunk:
    chunk: Chunk
    score: float


class Retriever(Protocol):
    def search(
        self, query: str, k: int = 8, iso3: Sequence[str] | None = None
    ) -> list[ScoredChunk]: ...


def build_chunks(paragraphs: Sequence[Paragraph], doc_meta: dict[str, dict]) -> list[Chunk]:
    chunks = []
    for p in paragraphs:
        meta = doc_meta.get(p.doc_id, {})
        chunks.append(
            Chunk(
                doc_id=p.doc_id,
                symbol=meta.get("symbol"),
                countries=meta.get("countries", ""),
                iso3=tuple(meta.get("iso3", ())),
                period=meta.get("period"),
                page=p.page,
                paragraph_number=p.number,
                section=p.section.value,
                output_label=p.output_label,
                text=p.text,
            )
        )
    return chunks


class BM25Retriever:
    def __init__(self, chunks: Sequence[Chunk]) -> None:
        if not chunks:
            raise ValueError("No paragraphs indexed; run `cpd extract` first")
        self.chunks = list(chunks)
        corpus = [tokenize(f"{c.countries} {c.text}") for c in self.chunks]
        self._bm25 = BM25Okapi(corpus)

    def search(
        self, query: str, k: int = 8, iso3: Sequence[str] | None = None
    ) -> list[ScoredChunk]:
        scores = self._bm25.get_scores(tokenize(query))
        wanted = {i.upper() for i in iso3} if iso3 else None
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        out: list[ScoredChunk] = []
        for i in ranked:
            if scores[i] <= 0:
                break
            chunk = self.chunks[i]
            if wanted and not wanted.intersection(chunk.iso3):
                continue
            out.append(ScoredChunk(chunk, float(scores[i])))
            if len(out) == k:
                break
        return out
