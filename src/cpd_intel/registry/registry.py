"""Turn master sheet rows (and optional extra registry rows) into CPD documents.

One document may cover several countries (Pacific and Caribbean multi country
programmes), so documents are keyed by URL and carry a tuple of ISO3 codes.
"""

from __future__ import annotations

import csv
import hashlib
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from cpd_intel.domain import Country, CPDDocument, DocumentStatus
from cpd_intel.registry.master_sheet import MasterSheetRow

log = logging.getLogger(__name__)

_SYMBOL = re.compile(r"CPD[._\s]+([A-Z]{3})[._\s]+(\d{1,2})(?!\d)", re.IGNORECASE)
_PERIOD = re.compile(r"((?:19|20)\d{2})\s*\D{1,5}\s*((?:19|20)\d{2})")
_YEAR = re.compile(r"(?:19|20)\d{2}")


def parse_symbol(url: str) -> str | None:
    """'.../DP.FPA_.CPD_.KEN_.10%20-%20Kenya...' -> 'DP/FPA/CPD/KEN/10'."""
    m = _SYMBOL.search(unquote(url))
    return f"DP/FPA/CPD/{m.group(1).upper()}/{int(m.group(2))}" if m else None


def parse_period(period: str | None) -> tuple[int | None, int | None]:
    if not period:
        return None, None
    if m := _PERIOD.search(period):
        return int(m.group(1)), int(m.group(2))
    years = [int(y) for y in _YEAR.findall(period)]
    return (years[0], years[-1]) if years else (None, None)


def _status(url: str, period: str | None) -> DocumentStatus:
    low = unquote(url).lower()
    if "draft" in low:
        return DocumentStatus.DRAFT
    if period and "extended" in period.lower():
        return DocumentStatus.EXTENSION
    return DocumentStatus.FINAL if url.lower().endswith(".pdf") else DocumentStatus.UNKNOWN


def make_doc_id(url: str, symbol: str | None) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    if symbol:
        return f"{symbol.split('/CPD/')[-1].replace('/', '-').lower()}-{digest}"
    return f"doc-{digest}"


@dataclass(frozen=True)
class RegistryRow:
    country: str
    url: str
    period: str | None
    language: str = "en"


def rows_from_master(rows: Iterable[MasterSheetRow]) -> list[RegistryRow]:
    return [
        RegistryRow(r.country, r.url, r.period)
        for r in rows
        if r.url and r.url.startswith("http") and (r.cpd_available or "").lower() != "no"
    ]


def rows_from_extra_csv(path: Path) -> list[RegistryRow]:
    """Optional extra registry (historical cycles, language versions). See README."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return [
            RegistryRow(
                r["country"].strip(),
                r["url"].strip(),
                (r.get("period") or "").strip() or None,
                (r.get("language") or "en").strip() or "en",
            )
            for r in csv.DictReader(fh)
            if (r.get("url") or "").strip()
        ]


def build_documents(
    rows: Iterable[RegistryRow], countries: dict[str, Country]
) -> list[CPDDocument]:
    grouped: dict[str, dict] = {}
    for row in rows:
        country = countries.get(row.country)
        if country is None:
            log.warning("Unknown country %r (add it to config/countries.csv); skipped", row.country)
            continue
        entry = grouped.setdefault(row.url, {"row": row, "iso3": []})
        if country.iso3 not in entry["iso3"]:
            entry["iso3"].append(country.iso3)

    docs = []
    for url, entry in grouped.items():
        first: RegistryRow = entry["row"]
        symbol = parse_symbol(url)
        start, end = parse_period(first.period)
        docs.append(
            CPDDocument(
                doc_id=make_doc_id(url, symbol),
                url=url,
                symbol=symbol,
                period=first.period,
                start_year=start,
                end_year=end,
                status=_status(url, first.period),
                language=first.language,
                countries=tuple(sorted(entry["iso3"])),
            )
        )
    return docs
