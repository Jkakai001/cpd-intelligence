from __future__ import annotations

from pathlib import Path

import pytest

from cpd_intel.codebook import Codebook, load_codebook
from cpd_intel.config import PROJECT_ROOT, Settings
from cpd_intel.registry import load_countries
from cpd_intel.storage import Repository

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]


@pytest.fixture(scope="session")
def codebook() -> Codebook:
    return load_codebook(PROJECT_ROOT / "config" / "codebook.yaml")


@pytest.fixture(scope="session")
def countries():
    return load_countries(PROJECT_ROOT / "config" / "countries.csv")


@pytest.fixture()
def repo(tmp_path: Path) -> Repository:
    return Repository(tmp_path / "test.sqlite")


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    """Isolated settings: temp database and folders, no API key, real config files."""
    return Settings(
        _env_file=None,
        anthropic_api_key=None,
        db_path=tmp_path / "db.sqlite",
        data_dir=tmp_path / "data",
        outputs_dir=tmp_path / "outputs",
        pdf_dir=tmp_path / "pdfs",
        registry_extra_path=tmp_path / "none.csv",
    )


SAMPLE_CPD_TEXT = [
    """I. Programme rationale
1. Kenya has a population of 51 million. The civil registration and vital statistics system
remains weak, with birth registration completeness at 64 per cent.
""",
    """II. Programme priorities and partnerships
Output 3. Strengthened national capacity for population data.
14. UNFPA will support digitization of civil registration and strengthening of
vital statistics reports, in partnership with the Civil Registration Service.
15. UNFPA will also support the national census.
""",
    """Annex. Results and resources framework
Output 3 indicator: Proportion of deaths registered with a civil authority.
Baseline: 42% (2016); Target: 60% (2026)
""",
]


def make_pdf(path: Path, pages: list[str] = SAMPLE_CPD_TEXT) -> Path:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((50, 72), text, fontsize=10)
    doc.save(path)
    doc.close()
    return path
