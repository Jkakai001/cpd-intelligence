from cpd_intel.codebook.loader import parse_codebook
from cpd_intel.domain import Paragraph, Section
from cpd_intel.search import KeywordMatcher


def para(text: str, section: Section = Section.PRIORITIES) -> Paragraph:
    return Paragraph(
        doc_id="d1",
        index=0,
        page=3,
        number="17",
        section=section,
        output_label="Output 1",
        text=text,
    )


def test_finds_outcomes_and_support(codebook):
    hits = KeywordMatcher(codebook, ["crvs"]).match_paragraph(
        para(
            "(g) updating the situation analysis on civil registration and vital statistics and "
            "strengthening the existing system"
        )
    )
    by_outcome = {h.outcome_id: h for h in hits}
    assert {"crvs_system", "vital_statistics"} <= set(by_outcome)
    assert "assessment" in by_outcome["crvs_system"].support_types
    assert by_outcome["crvs_system"].paragraph_number == "17"


def test_multilingual(codebook):
    hits = KeywordMatcher(codebook, ["crvs"]).match_paragraph(
        para("Moderniser l'état civil et les actes de naissance")
    )
    assert {h.outcome_id for h in hits} == {"crvs_system", "birth_registration"}


def test_no_false_positive_for_refugee_registration(codebook):
    assert (
        KeywordMatcher(codebook, ["crvs"]).match_paragraph(
            para("hosting 2.8 million registered Syrians")
        )
        == []
    )


def test_exclusions_drop_overlapping_hits():
    cb = parse_codebook(
        {
            "version": "t",
            "support_types": {},
            "exclusions": ["patient registry"],
            "themes": {
                "x": {
                    "label": "X",
                    "outcomes": {"reg": {"label": "Registry", "terms": {"en": ["registry"]}}},
                }
            },
        }
    )
    m = KeywordMatcher(cb)
    assert m.match_paragraph(para("a national patient registry")) == []
    assert len(m.match_paragraph(para("the civil registry office"))) == 1


def test_theme_filter(codebook):
    m = KeywordMatcher(codebook, ["census"])
    hits = m.match_paragraph(
        para("support the 2030 population and housing census and civil registration")
    )
    assert {h.theme_id for h in hits} == {"census"}
