"""PDF text extraction (PyMuPDF). Returns text per page, preserving reading order."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from cpd_intel.exceptions import ExtractionError

log = logging.getLogger(__name__)

try:  # PyMuPDF >= 1.24 exposes `pymupdf`; older releases only `fitz`.
    import pymupdf as _pdf
except ImportError:  # pragma: no cover
    import fitz as _pdf  # type: ignore[no-redef, unused-ignore]

MIN_CHARS_PER_PAGE = 40  # below this on average, the PDF is probably scanned


@dataclass(frozen=True)
class PageText:
    page: int  # 1 based
    text: str


def read_pdf(path: Path) -> list[PageText]:
    try:
        with _pdf.open(path) as doc:
            pages = [
                PageText(i + 1, page.get_text("text", sort=True)) for i, page in enumerate(doc)
            ]
    except Exception as exc:  # PyMuPDF raises several unrelated types
        raise ExtractionError(f"Cannot read PDF {path.name}: {exc}") from exc
    if not pages:
        raise ExtractionError(f"PDF has no pages: {path.name}")
    avg = sum(len(p.text.strip()) for p in pages) / len(pages)
    if avg < MIN_CHARS_PER_PAGE:
        log.warning("%s looks scanned (%.0f chars/page); OCR it before analysis", path.name, avg)
    return pages
