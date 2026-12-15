"""Split CPD page text into paragraphs tagged with section and output.

CPDs follow a stable Executive Board template: numbered paragraphs, sections I to IV and
an annexed results and resources framework (RRF). The segmenter tracks the current
section and the current output ("Output 3") so every paragraph carries its context.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from cpd_intel.domain import Paragraph, Section
from cpd_intel.extraction.pdf_reader import PageText
from cpd_intel.search.normalize import normalize

_NUMBERED = re.compile(r"^\s*(\d{1,3})\.\s+\S")
_OUTPUT = re.compile(
    r"^\s*(?:output|produit|producto|realizacion|resultado|produto)\s*(?:no\.?\s*)?(\d{1,2})\b",
    re.IGNORECASE,
)
_PAGE_FURNITURE = re.compile(
    r"^\s*(\d{1,3}/\d{1,3}|\d{1,3}|DP/FPA/CPD/\S+|[0-9]{2}-[0-9]{5}.*)\s*$"
)
MIN_PARAGRAPH_CHARS = 25


@dataclass
class _State:
    section: Section = Section.UNKNOWN
    output: str | None = None
    number: str | None = None
    page: int = 1


class Segmenter:
    def __init__(self, section_patterns: Mapping[str, Sequence[str]]) -> None:
        self._sections: list[tuple[Section, re.Pattern[str]]] = []
        for key, patterns in section_patterns.items():
            section = Section(key)
            self._sections.extend((section, re.compile(p)) for p in patterns)

    def _section_for(self, line: str) -> Section | None:
        norm = normalize(line)
        if len(norm) > 120:
            return None
        for section, pattern in self._sections:
            if pattern.search(norm):
                return section
        return None

    def segment(self, doc_id: str, pages: Iterable[PageText]) -> list[Paragraph]:
        paragraphs: list[Paragraph] = []
        buf: list[str] = []
        state = _State()

        def flush() -> None:
            text = _join(buf)
            buf.clear()
            if len(text) >= MIN_PARAGRAPH_CHARS:
                paragraphs.append(
                    Paragraph(
                        doc_id=doc_id,
                        index=len(paragraphs),
                        page=state.page,
                        number=state.number,
                        section=state.section,
                        output_label=state.output,
                        text=text,
                    )
                )
            state.number = None

        for page in pages:
            for raw in page.text.splitlines():
                line = raw.rstrip()
                if not line.strip():
                    flush()
                    continue
                if _PAGE_FURNITURE.match(line):
                    continue
                section = self._section_for(line)
                if section is not None:
                    flush()
                    state.section = section
                    state.output = None
                    state.page = page.page
                    continue
                if m := _OUTPUT.match(line):
                    flush()
                    state.output = f"Output {int(m.group(1))}"
                if m := _NUMBERED.match(line):
                    flush()
                    state.number = m.group(1)
                if not buf:
                    state.page = page.page
                buf.append(line.strip())
            # Paragraphs may continue across a page break; headers/footers are skipped above.
        flush()
        return paragraphs


def _join(lines: list[str]) -> str:
    out = ""
    for line in lines:
        if out.endswith("-") and line[:1].islower():
            out = out[:-1] + line  # re-join words hyphenated across lines
        else:
            out = f"{out} {line}" if out else line
    return re.sub(r"\s+", " ", out).strip()
