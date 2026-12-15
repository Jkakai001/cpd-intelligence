"""Read the team's master mapping workbook.

Columns are located by header text, not position, so the team can insert or reorder
columns without breaking the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import openpyxl

from cpd_intel.exceptions import RegistryError

HEADERS = {
    "region": "region",
    "country": "country / territory",
    "cpd_available": "cpd available?",
    "period": "cpd period",
    "url": "link to actual cpd",
    "crvs_mentioned": "is crvs mentioned in cpd?",
    "crvs_reference": "crvs reference / priority in cpd",
    "crvs_summary": "what the cpd says about crvs",
    "decision": "country screening decision",
}
REQUIRED = ("country", "url")


@dataclass(frozen=True)
class MasterSheetRow:
    row: int
    region: str
    country: str
    cpd_available: str | None
    period: str | None
    url: str | None
    crvs_mentioned: str | None
    crvs_reference: str | None
    crvs_summary: str | None
    decision: str | None


def _clean(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def read_master_sheet(
    path: Path, sheet: str | None = None, max_header_row: int = 15
) -> list[MasterSheetRow]:
    if not path.exists():
        raise RegistryError(f"Master sheet not found: {path}")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[sheet] if sheet else wb.worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()

    header_idx, columns = None, {}
    for i, row in enumerate(rows[:max_header_row]):
        labels = {(_clean(v) or "").lower(): j for j, v in enumerate(row)}
        found = {key: labels[h] for key, h in HEADERS.items() if h in labels}
        if all(k in found for k in REQUIRED):
            header_idx, columns = i, found
            break
    if header_idx is None:
        raise RegistryError(f"Could not find the header row (need {REQUIRED}) in {path.name}")

    def get(row: tuple, key: str) -> str | None:
        j = columns.get(key)
        return _clean(row[j]) if j is not None and j < len(row) else None

    out: list[MasterSheetRow] = []
    for offset, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        country = get(row, "country")
        if not country:
            continue
        out.append(
            MasterSheetRow(
                row=offset,
                region=get(row, "region") or "",
                country=country,
                cpd_available=get(row, "cpd_available"),
                period=get(row, "period"),
                url=get(row, "url"),
                crvs_mentioned=get(row, "crvs_mentioned"),
                crvs_reference=get(row, "crvs_reference"),
                crvs_summary=get(row, "crvs_summary"),
                decision=get(row, "decision"),
            )
        )
    return out
