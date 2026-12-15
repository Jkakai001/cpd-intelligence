"""Obtain CPD PDFs: first from a local repository folder, otherwise over HTTP.

Downloads are idempotent (skipped when a valid file exists), atomic (written to a temp
file then renamed) and validated (PDF magic bytes) so a half written or HTML error page
never enters the pipeline.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import tempfile
from pathlib import Path

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from cpd_intel.domain import CPDDocument
from cpd_intel.exceptions import DownloadError

log = logging.getLogger(__name__)
_PDF_MAGIC = b"%PDF"
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class _Retryable(Exception):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_pdf(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(4) == _PDF_MAGIC
    except OSError:
        return False


def _alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


class DocumentFetcher:
    def __init__(
        self,
        pdf_dir: Path,
        source_dir: Path | None = None,
        timeout: int = 60,
        user_agent: str = "cpd-intel",
        session: requests.Session | None = None,
    ) -> None:
        self.pdf_dir = pdf_dir
        self.source_dir = source_dir
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        self._source_index: list[Path] | None = None

    def target_path(self, doc: CPDDocument) -> Path:
        return self.pdf_dir / f"{doc.doc_id}.pdf"

    def fetch(self, doc: CPDDocument, force: bool = False) -> Path:
        target = self.target_path(doc)
        if target.exists() and is_pdf(target) and not force:
            return target
        local = self._find_in_source(doc)
        if local is not None:
            log.info("%s: copied from repository %s", doc.doc_id, local.name)
            self._atomic_copy(local, target)
            return target
        try:
            self._download(doc.url, target)
        except _Retryable as exc:
            raise DownloadError(f"Gave up after retries ({exc}): {doc.url}") from exc
        log.info("%s: downloaded", doc.doc_id)
        return target

    # Local repository lookup by CPD symbol, e.g. 'ken10' appears in 'DP.FPA_.CPD_.KEN_.10 - Kenya.pdf'.
    def _find_in_source(self, doc: CPDDocument) -> Path | None:
        if not self.source_dir or not doc.symbol:
            return None
        if self._source_index is None:
            self._source_index = (
                sorted(self.source_dir.rglob("*.pdf")) if self.source_dir.exists() else []
            )
        iso3, number = doc.symbol.split("/")[-2:]
        key = f"cpd{iso3.lower()}{number}"
        candidates = [
            p
            for p in self._source_index
            if re.search(rf"{key}(?!\d)", _alnum(p.name)) and is_pdf(p)
        ]
        if not candidates:
            return None
        # Prefer final English versions when several language/draft variants exist.
        candidates.sort(
            key=lambda p: ("draft" in p.name.lower(), not re.search(r"eng|_en\b", p.name.lower()))
        )
        return candidates[0]

    def _atomic_copy(self, src: Path, target: Path) -> None:
        with tempfile.NamedTemporaryFile(dir=self.pdf_dir, delete=False, suffix=".part") as tmp:
            tmp_path = Path(tmp.name)
        shutil.copyfile(src, tmp_path)
        tmp_path.replace(target)

    @retry(
        retry=retry_if_exception_type(_Retryable),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        reraise=True,
    )
    def _download(self, url: str, target: Path) -> None:
        try:
            resp = self.session.get(url, timeout=self.timeout, stream=True)
        except (requests.ConnectionError, requests.Timeout) as exc:
            raise _Retryable(str(exc)) from exc
        if resp.status_code in _RETRYABLE_STATUS:
            raise _Retryable(f"HTTP {resp.status_code}")
        if resp.status_code != 200:
            raise DownloadError(f"HTTP {resp.status_code} for {url}")
        with tempfile.NamedTemporaryFile(dir=self.pdf_dir, delete=False, suffix=".part") as tmp:
            for chunk in resp.iter_content(chunk_size=1 << 16):
                tmp.write(chunk)
            tmp_path = Path(tmp.name)
        if not is_pdf(tmp_path):
            tmp_path.unlink(missing_ok=True)
            raise DownloadError(f"Not a PDF (likely a web page, not a document link): {url}")
        tmp_path.replace(target)
