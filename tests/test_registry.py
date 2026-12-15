import pytest

from cpd_intel.config import PROJECT_ROOT
from cpd_intel.domain import DocumentStatus
from cpd_intel.registry import build_documents, parse_period, parse_symbol, read_master_sheet
from cpd_intel.registry.registry import RegistryRow, rows_from_master


@pytest.mark.parametrize(
    ("url", "symbol"),
    [
        ("https://x/DP.FPA_.CPD_.KEN_.10%20-%20Kenya%20CPD%20-%20FINAL.pdf", "DP/FPA/CPD/KEN/10"),
        ("https://x/DP_FPA_CPD_IND_10_eng.pdf", "DP/FPA/CPD/IND/10"),
        ("https://x/ENG_DP.FPA_.CPD_.BGD_.10_-_Bangladesh.pdf", "DP/FPA/CPD/BGD/10"),
        ("https://x/publications/some-page", None),
    ],
)
def test_parse_symbol(url, symbol):
    assert parse_symbol(url) == symbol


@pytest.mark.parametrize(
    ("period", "years"),
    [
        ("2023–2027", (2023, 2027)),
        ("2022–2026 (extended to 2027)", (2022, 2026)),
        ("Last CPD 2015–2019", (2015, 2019)),
        (None, (None, None)),
        ("Not applicable", (None, None)),
    ],
)
def test_parse_period(period, years):
    assert parse_period(period) == years


def test_multi_country_documents_are_deduplicated(countries):
    url = "https://x/DP.FPA_.CPD_.PIC_.7%20-%20Pacific.pdf"
    docs = build_documents(
        [
            RegistryRow("Fiji", url, "2023–2027"),
            RegistryRow("Samoa", url, "2023–2027"),
            RegistryRow("Atlantis", "https://y.pdf", None),
        ],
        countries,
    )
    assert len(docs) == 1
    assert docs[0].countries == ("FJI", "WSM")
    assert docs[0].status is DocumentStatus.FINAL


def test_reads_real_master_sheet(countries):
    rows = read_master_sheet(PROJECT_ROOT / "data" / "input" / "CPD_CRVS_Master_Mapping.xlsx")
    assert len(rows) == 154
    assert {r.country for r in rows} <= set(countries)
    assert len(rows_from_master(rows)) >= 140
