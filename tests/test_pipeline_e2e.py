"""End to end: local repository PDF -> registry -> fetch -> extract -> analyse -> outputs."""

from pathlib import Path

import openpyxl

from cpd_intel.codebook import load_codebook
from cpd_intel.domain import CommitmentLevel
from cpd_intel.ingestion import DocumentFetcher
from cpd_intel.pipeline import Pipeline
from cpd_intel.rag import BM25Retriever, answer_question, build_chunks
from cpd_intel.registry import load_countries
from cpd_intel.reports import render_profiles
from cpd_intel.scoring import country_scores
from cpd_intel.storage import Repository
from cpd_intel.viz import build_dashboard
from tests.conftest import make_pdf

URL = "https://www.unfpa.org/sites/default/files/board-documents/main-document/DP.FPA_.CPD_.KEN_.10%20-%20Kenya%20CPD%20-%20FINAL.pdf"


def _master_sheet(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["CPD, CRVS Country Master Mapping Sheet"])
    ws.append([])
    ws.append([])
    ws.append(
        [
            "Region",
            "Country / Territory",
            "CPD Available?",
            "CPD Period",
            "Link to Actual CPD",
            "Is CRVS mentioned in CPD?",
            "CRVS reference / priority in CPD",
            "What the CPD says about CRVS",
        ]
    )
    ws.append(
        [
            "East & Southern Africa",
            "Kenya",
            "Yes",
            "2022–2026",
            URL,
            "Yes – explicit CRVS/civil-registration reference",
            "explicit civil registration reference",
            "Civil registration supported as an administrative data source.",
        ]
    )
    ws.append(["Arab States", "Oman", "No", "Not applicable", None, "Not applicable", None, None])
    wb.save(path)
    return path


def test_full_pipeline(tmp_path, settings):
    source = tmp_path / "repository"
    source.mkdir()
    make_pdf(source / "DP.FPA_.CPD_.KEN_.10 - Kenya CPD - FINAL.pdf")
    settings = settings.model_copy(
        update={"master_sheet": _master_sheet(tmp_path / "master.xlsx"), "source_dir": source}
    )
    settings.ensure_dirs()
    codebook = load_codebook(settings.codebook_path)
    pipe = Pipeline(
        settings,
        Repository(settings.db_path),
        codebook,
        load_countries(settings.countries_path),
        DocumentFetcher(settings.pdf_dir, source),
    )

    assert pipe.sync_registry().ok == 1
    assert pipe.import_manual().ok == 1
    assert pipe.fetch().ok == 1
    assert pipe.fetch().skipped == 1  # idempotent
    assert pipe.extract().ok == 1
    report = pipe.analyse(["crvs"], use_llm=False)
    assert report.ok == 1
    assert pipe.analyse(["crvs"], use_llm=False).skipped == 1

    scores = country_scores(pipe.repo, "crvs").set_index("iso3")
    ken = scores.loc["KEN"]
    assert ken["source"] == "rule"
    assert ken["level"] == CommitmentLevel.INDICATOR  # deaths registered in the results framework
    assert {"crvs_system", "vital_statistics", "death_registration"} <= set(ken["outcomes"])
    assert "digitalization" in ken["support_types"]

    out = build_dashboard(
        scores.reset_index(),
        codebook,
        "crvs",
        tmp_path / "dash.html",
        all_cycles=country_scores(pipe.repo, "crvs", current_only=False),
    )
    html = out.read_text(encoding="utf-8")
    assert "Kenya" in html and "PlotlyGeoAssets" in html
    assert 'id="selRegion"' in html and "East &amp; Southern Africa" in html  # region filter
    assert render_profiles(pipe.repo, codebook, "crvs", tmp_path / "profiles", iso3=["KEN"])

    meta = {
        d.doc_id: {"symbol": d.symbol, "iso3": d.countries, "countries": "Kenya"}
        for d in pipe.repo.list_documents()
    }
    retriever = BM25Retriever(build_chunks(pipe.repo.get_paragraphs(), meta))
    ans = answer_question("digitization of civil registration", retriever, client=None)
    assert ans.passages and "DP/FPA/CPD/KEN/10" in ans.text


def test_answer_question_expands_query_before_search():
    from cpd_intel.rag.retriever import Chunk, ScoredChunk

    class Recorder:
        query = ""

        def search(self, query, k=8, iso3=None):
            self.query = query
            chunk = Chunk("d", "DP/FPA/CPD/KEN/10", "Kenya", ("KEN",), None, 1, "5", "x", None, "t")
            return [ScoredChunk(chunk, 1.0)]

    class Client:
        model = "m"

        def text(self, *, system, user, max_tokens=None):
            return "digitalization numerisation" if "keywords" in system else "answer"

    rec = Recorder()
    ans = answer_question("digitising civil registration", rec, Client())
    assert "digitalization" in rec.query and ans.text == "answer"
