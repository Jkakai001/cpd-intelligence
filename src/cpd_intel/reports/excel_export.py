"""Export scores and evidence to a new Excel workbook (never overwrites the master sheet)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from cpd_intel.codebook import Codebook


def export_workbook(
    current: pd.DataFrame, findings: pd.DataFrame, codebook: Codebook, theme_id: str, out_path: Path
) -> Path:
    theme = codebook.theme(theme_id)
    outcome_labels = {o.id: o.label for o in theme.outcomes}
    support_labels = {s.id: s.label for s in codebook.support_types}
    scores = current.assign(
        outcomes=current["outcomes"].map(lambda v: "; ".join(outcome_labels.get(o, o) for o in v)),
        support_types=current["support_types"].map(
            lambda v: "; ".join(support_labels.get(s, s) for s in v)
        ),
    )[
        [
            "region",
            "name",
            "iso3",
            "symbol",
            "period",
            "status",
            "level",
            "level_label",
            "outcomes",
            "support_types",
            "source",
            "quote",
            "url",
        ]
    ]
    evidence = findings.assign(
        outcome=findings["outcome_id"].map(lambda o: outcome_labels.get(o, o)),
        support_types=findings["support_types"].map(
            lambda v: "; ".join(support_labels.get(s, s) for s in v)
        ),
    )[
        [
            "symbol",
            "period",
            "source",
            "outcome",
            "level",
            "section",
            "output_label",
            "paragraph_number",
            "page",
            "support_types",
            "quote",
            "confidence",
            "model",
            "codebook_version",
            "url",
        ]
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(out_path, engine="openpyxl") as xw:
        scores.to_excel(xw, sheet_name="country_scores", index=False)
        evidence.to_excel(xw, sheet_name="evidence", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = min(60, max(10, *(len(str(c.value or "")) for c in col[:200])))
                ws.column_dimensions[col[0].column_letter].width = width
    return out_path
