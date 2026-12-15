from cpd_intel.domain import Section
from cpd_intel.extraction import PageText, Segmenter


def test_sections_outputs_numbers_and_hyphenation(codebook):
    pages = [
        PageText(
            1,
            "I. Programme rationale\n1. The civil regis-\ntration system is weak and needs support.\n",
        ),
        PageText(
            2,
            "DP/FPA/CPD/KEN/10\nII. Programme priorities and partnerships\nOutput 3. Strengthened data.\n"
            "14. UNFPA will support vital statistics reports across counties.\n2/14\n",
        ),
        PageText(
            3,
            "RESULTS AND RESOURCES FRAMEWORK\nOutput 3 indicator: deaths registered with a civil authority\n",
        ),
    ]
    paras = Segmenter(codebook.sections).segment("d", pages)
    first = paras[0]
    assert first.section is Section.RATIONALE and first.number == "1"
    assert "civil registration system" in first.text
    p14 = next(p for p in paras if p.number == "14")
    assert p14.section is Section.PRIORITIES and p14.output_label == "Output 3" and p14.page == 2
    assert paras[-1].section is Section.RESULTS_FRAMEWORK
    assert all("DP/FPA/CPD/KEN/10" not in p.text for p in paras)
