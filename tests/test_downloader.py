from pathlib import Path

import pytest

from cpd_intel.domain import CPDDocument
from cpd_intel.exceptions import DownloadError
from cpd_intel.ingestion import DocumentFetcher
from tests.conftest import make_pdf


class FakeResponse:
    def __init__(self, status: int, body: bytes):
        self.status_code = status
        self._body = body

    def iter_content(self, chunk_size: int):
        yield self._body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.headers: dict = {}
        self.calls = 0

    def get(self, url, timeout, stream):
        self.calls += 1
        return self.responses.pop(0)


DOC = CPDDocument(doc_id="ken-10-x", url="https://x/k.pdf", symbol="DP/FPA/CPD/KEN/10")


def test_downloads_valid_pdf_and_is_idempotent(tmp_path: Path):
    session = FakeSession([FakeResponse(200, b"%PDF-1.7 body")])
    fetcher = DocumentFetcher(tmp_path, session=session)
    path = fetcher.fetch(DOC)
    assert path.read_bytes().startswith(b"%PDF")
    fetcher.fetch(DOC)
    assert session.calls == 1
    assert not list(tmp_path.glob("*.part"))


def test_rejects_html_and_http_errors(tmp_path: Path):
    with pytest.raises(DownloadError, match="Not a PDF"):
        DocumentFetcher(tmp_path, session=FakeSession([FakeResponse(200, b"<html>")])).fetch(DOC)
    with pytest.raises(DownloadError, match="HTTP 404"):
        DocumentFetcher(tmp_path, session=FakeSession([FakeResponse(404, b"")])).fetch(DOC)
    assert not list(tmp_path.glob("*.part"))


def test_retries_transient_errors(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda s: None)
    session = FakeSession([FakeResponse(503, b""), FakeResponse(200, b"%PDF-1.7")])
    DocumentFetcher(tmp_path, session=session).fetch(DOC)
    assert session.calls == 2


def test_prefers_local_repository_final_english(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_pdf(repo / "DP.FPA_.CPD_.KEN_.10 - Kenya CPD - DRAFT final.pdf")
    make_pdf(repo / "ENG_DP.FPA_.CPD_.KEN_.10 - Kenya CPD - FINAL.pdf")
    make_pdf(repo / "DP.FPA_.CPD_.KEN_.100 - other.pdf")
    session = FakeSession([])
    fetcher = DocumentFetcher(tmp_path / "pdfs", source_dir=repo, session=session)
    assert fetcher._find_in_source(DOC).name.startswith("ENG_")
    fetcher.fetch(DOC)
    assert session.calls == 0
