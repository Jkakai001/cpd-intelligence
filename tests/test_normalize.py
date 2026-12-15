import re

import pytest

from cpd_intel.search.normalize import normalize, term_to_pattern


def test_normalize_accents_quotes_dashes():
    assert normalize("État  civil – l’acte") == "etat civil - l acte"


@pytest.mark.parametrize(
    ("term", "text", "expected"),
    [
        ("civil registration", "strengthening Civil-Registration systems", True),
        ("birth certificate*", "issuing birth certificates", True),
        ("vital statistics report", "routine vital statistics reports", True),
        ("crvs", "eCRVS rollout", False),  # word boundary
        ("d etat civil", "faits d'état civil", True),
        ("regex:\\b16\\.9\\b", "sdg target 16.9", True),
    ],
)
def test_term_patterns(term, text, expected):
    assert bool(re.search(term_to_pattern(term), normalize(text))) is expected


def test_empty_term_rejected():
    with pytest.raises(ValueError):
        term_to_pattern("  ")
