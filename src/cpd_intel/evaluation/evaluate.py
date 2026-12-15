"""Measure automated extraction against the manually reviewed sheet (the reference set).

Reports exact level agreement, agreement within one level, and precision/recall for the
binary question the donor cares about: does the CPD commit to the theme (level >= 2)?
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from cpd_intel.domain import CommitmentLevel, FindingSource
from cpd_intel.scoring import document_scores
from cpd_intel.storage import Repository


@dataclass(frozen=True)
class EvaluationResult:
    n: int
    exact_agreement: float
    within_one: float
    precision: float
    recall: float
    f1: float
    confusion: pd.DataFrame
    disagreements: pd.DataFrame

    def summary(self) -> str:
        return (
            f"documents compared: {self.n}\nexact level agreement: {self.exact_agreement:.0%}\n"
            f"within one level: {self.within_one:.0%}\ncommitment (level>=2) precision: "
            f"{self.precision:.0%}, recall: {self.recall:.0%}, F1: {self.f1:.0%}"
        )


def evaluate_against_manual(
    repo: Repository, theme_id: str, candidate: FindingSource = FindingSource.RULE
) -> EvaluationResult:
    ref = document_scores(repo, theme_id, [FindingSource.MANUAL])[["doc_id", "level"]]
    auto = document_scores(repo, theme_id, [candidate])[["doc_id", "level", "quote"]]
    df = ref.merge(auto, on="doc_id", suffixes=("_manual", "_auto"))
    if df.empty:
        raise ValueError(f"No documents scored by both manual and {candidate.value}")
    m, a = df["level_manual"], df["level_auto"]
    tp = int(((m >= 2) & (a >= 2)).sum())
    fp = int(((m < 2) & (a >= 2)).sum())
    fn = int(((m >= 2) & (a < 2)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    names = {lvl.value: lvl.label for lvl in CommitmentLevel}
    confusion = pd.crosstab(
        m.map(names), a.map(names), rownames=["manual"], colnames=[candidate.value]
    )
    symbols = repo.frame("SELECT doc_id, symbol FROM documents")
    disagreements = df[m != a].merge(symbols, on="doc_id", how="left")
    return EvaluationResult(
        len(df),
        float((m == a).mean()),
        float(((m - a).abs() <= 1).mean()),
        precision,
        recall,
        f1,
        confusion,
        disagreements,
    )
