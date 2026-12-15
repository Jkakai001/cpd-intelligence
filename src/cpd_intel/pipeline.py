"""Pipeline orchestration. Each stage is idempotent and can be run on its own:

registry -> import-manual -> fetch -> extract -> analyse -> (scores, viz, profiles, ask)

Dependencies are injected, so stages are testable with fakes and the LLM is optional.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from cpd_intel.codebook import Codebook
from cpd_intel.config import Settings
from cpd_intel.domain import Country, CPDDocument, Finding, FindingSource, KeywordHit
from cpd_intel.exceptions import CPDIntelError
from cpd_intel.extraction import Segmenter, read_pdf
from cpd_intel.ingestion import DocumentFetcher, sha256_file
from cpd_intel.ingestion.manual_import import findings_from_sheet
from cpd_intel.llm import Classifier, LLMClassifier, RuleBasedClassifier
from cpd_intel.llm.base import LLMClient
from cpd_intel.registry import build_documents, read_master_sheet
from cpd_intel.registry.registry import rows_from_extra_csv, rows_from_master
from cpd_intel.search import KeywordMatcher
from cpd_intel.storage import Repository

log = logging.getLogger(__name__)


@dataclass
class StageReport:
    stage: str
    ok: int = 0
    skipped: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return f"{self.stage}: {self.ok} ok, {self.skipped} skipped, {self.failed} failed"


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        repo: Repository,
        codebook: Codebook,
        countries: dict[str, Country],
        fetcher: DocumentFetcher,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.codebook = codebook
        self.countries = countries
        self.fetcher = fetcher
        self.llm_client = llm_client
        self.segmenter = Segmenter(codebook.sections)
        self._iso_names = {c.iso3: c.name for c in countries.values()}

    # Stage 1: registry
    def sync_registry(self) -> StageReport:
        report = StageReport("registry")
        self.repo.upsert_countries(self.countries.values())
        rows = rows_from_master(read_master_sheet(self.settings.master_sheet))
        rows += rows_from_extra_csv(self.settings.registry_extra_path)
        docs = build_documents(rows, self.countries)
        report.ok = self.repo.upsert_documents(docs)
        return report

    # Stage 1b: reviewed screening from the master sheet
    def import_manual(self, theme_id: str = "crvs") -> StageReport:
        report = StageReport(f"import-manual[{theme_id}]")
        known = {d.doc_id for d in self.repo.list_documents()}
        by_doc = findings_from_sheet(
            read_master_sheet(self.settings.master_sheet), self.codebook, theme_id, known
        )
        for doc_id, findings in by_doc.items():
            positive = [f for f in findings if f.level > 0]
            self.repo.replace_findings(doc_id, [theme_id], FindingSource.MANUAL, positive)
            self.repo.record_runs(doc_id, [theme_id], FindingSource.MANUAL, self.codebook.version)
            report.ok += 1
        return report

    # Stage 2: documents
    def fetch(self, limit: int | None = None, force: bool = False) -> StageReport:
        report = StageReport("fetch")
        for doc in self.repo.list_documents()[:limit]:
            state = self.repo.document_state(doc.doc_id)
            if state.get("local_path") and not force and self.fetcher.target_path(doc).exists():
                report.skipped += 1
                continue
            try:
                path = self.fetcher.fetch(doc, force=force)
                self.repo.mark_downloaded(doc.doc_id, path, sha256_file(path))
                report.ok += 1
            except CPDIntelError as exc:
                self._fail(report, doc, exc)
        return report

    # Stage 3: text and structure
    def extract(self, force: bool = False) -> StageReport:
        report = StageReport("extract")
        for doc in self.repo.list_documents(only_downloaded=True):
            state = self.repo.document_state(doc.doc_id)
            if state.get("extracted_at") and not force:
                report.skipped += 1
                continue
            try:
                pages = read_pdf(self.fetcher.target_path(doc))
                paragraphs = self.segmenter.segment(doc.doc_id, pages)
                self.repo.replace_paragraphs(doc.doc_id, paragraphs, n_pages=len(pages))
                report.ok += 1
            except CPDIntelError as exc:
                self._fail(report, doc, exc)
        return report

    # Stage 4: keyword search + classification
    def classifier(self, use_llm: bool | None = None) -> Classifier:
        want_llm = self.llm_client is not None if use_llm is None else use_llm
        if want_llm and self.llm_client is None:
            raise CPDIntelError("LLM requested but ANTHROPIC_API_KEY is not set in .env")
        if want_llm:
            return LLMClassifier(self.llm_client, self.codebook, self.repo)  # type: ignore[arg-type]
        return RuleBasedClassifier(self.codebook)

    def analyse(
        self,
        theme_ids: Sequence[str] = ("crvs",),
        use_llm: bool | None = None,
        force: bool = False,
        workers: int = 4,
    ) -> StageReport:
        for t in theme_ids:
            self.codebook.theme(t)  # validate early
        classifier = self.classifier(use_llm)
        matcher = KeywordMatcher(self.codebook, theme_ids)
        runs = {
            (r.doc_id, r.theme_id)
            for r in self.repo.frame(
                "SELECT doc_id, theme_id FROM analysis_runs WHERE source=? AND codebook_version=?",
                (classifier.source.value, self.codebook.version),
            ).itertuples()
        }
        report = StageReport(f"analyse[{classifier.source.value}]")
        for doc in self.repo.list_documents(only_downloaded=True):
            if not force and all((doc.doc_id, t) in runs for t in theme_ids):
                report.skipped += 1
                continue
            paragraphs = self.repo.get_paragraphs(doc.doc_id)
            if not paragraphs:
                report.skipped += 1
                continue
            hits = matcher.match_document(paragraphs)
            findings = self._classify(classifier, hits, doc, workers)
            self.repo.replace_hits(doc.doc_id, theme_ids, hits, self.codebook.version)
            self.repo.replace_findings(doc.doc_id, theme_ids, classifier.source, findings)
            self.repo.record_runs(doc.doc_id, theme_ids, classifier.source, self.codebook.version)
            log.info("%s: %d hits, %d findings", doc.doc_id, len(hits), len(findings))
            report.ok += 1
        return report

    def _classify(
        self, classifier: Classifier, hits: list[KeywordHit], doc: CPDDocument, workers: int
    ) -> list[Finding]:
        names = ", ".join(self._iso_names.get(i, i) for i in doc.countries)

        def one(hit: KeywordHit) -> Finding | None:
            return classifier.classify(hit, country_names=names, symbol=doc.symbol)

        if isinstance(classifier, LLMClassifier) and workers > 1 and len(hits) > 1:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                results: Iterable[Finding | None] = list(pool.map(one, hits))
        else:
            results = [one(h) for h in hits]
        return [f for f in results if f is not None]

    def run_all(
        self, theme_ids: Sequence[str] = ("crvs",), use_llm: bool | None = None
    ) -> list[StageReport]:
        return [
            self.sync_registry(),
            self.import_manual(),
            self.fetch(),
            self.extract(),
            self.analyse(theme_ids, use_llm=use_llm),
        ]

    def _fail(self, report: StageReport, doc: CPDDocument, exc: Exception) -> None:
        report.failed += 1
        report.errors.append(f"{doc.doc_id}: {exc}")
        self.repo.mark_error(doc.doc_id, str(exc))
        log.warning("%s: %s", doc.doc_id, exc)
