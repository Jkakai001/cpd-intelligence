from cpd_intel.domain import CommitmentLevel, Country, CPDDocument, Finding, FindingSource
from cpd_intel.ingestion.manual_import import level_from_sheet
from cpd_intel.scoring import country_scores, document_scores
from cpd_intel.scoring.scorer import NO_CPD, NOT_SCREENED


def test_level_from_sheet():
    exp = "Yes – explicit CRVS/civil-registration reference"
    assert (
        level_from_sheet(exp, "explicit CRVS priority with indicator.") is CommitmentLevel.INDICATOR
    )
    assert level_from_sheet(exp, "activity level; no CRVS indicator.") is CommitmentLevel.ACTIVITY
    assert (
        level_from_sheet("Yes – indirect (birth/death registration indicator only)", "")
        is CommitmentLevel.BACKGROUND
    )
    assert level_from_sheet("No", "") is CommitmentLevel.NONE
    assert level_from_sheet("To verify", "") is None


def _setup(repo):
    repo.upsert_countries(
        [
            Country(name="Kenya", iso3="KEN", region="ESA"),
            Country(name="Oman", iso3="OMN", region="AS"),
            Country(name="Chad", iso3="TCD", region="WCA"),
        ]
    )
    repo.upsert_documents(
        [
            CPDDocument(
                doc_id="ken9", url="u9", start_year=2018, end_year=2022, countries=("KEN",)
            ),
            CPDDocument(
                doc_id="ken10", url="u10", start_year=2022, end_year=2026, countries=("KEN",)
            ),
            CPDDocument(
                doc_id="tcd8", url="t8", start_year=2024, end_year=2028, countries=("TCD",)
            ),
        ]
    )


def f(doc, level, source, outcome="crvs_system"):
    return Finding(
        doc_id=doc,
        theme_id="crvs",
        outcome_id=outcome,
        level=level,
        source=source,
        support_types=("digitalization",),
        quote="q",
    )


def test_source_priority_and_levels(repo):
    _setup(repo)
    repo.replace_findings(
        "ken10",
        ["crvs"],
        FindingSource.MANUAL,
        [f("ken10", CommitmentLevel.ACTIVITY, FindingSource.MANUAL)],
    )
    repo.record_runs("ken10", ["crvs"], FindingSource.MANUAL, "v")
    repo.replace_findings(
        "ken10",
        ["crvs"],
        FindingSource.RULE,
        [f("ken10", CommitmentLevel.INDICATOR, FindingSource.RULE)],
    )
    repo.record_runs("ken10", ["crvs"], FindingSource.RULE, "v")
    repo.record_runs("ken9", ["crvs"], FindingSource.RULE, "v")  # analysed, nothing found

    scores = document_scores(repo, "crvs").set_index("doc_id")
    assert scores.loc["ken10", "level"] == 3 and scores.loc["ken10", "source"] == "rule"
    assert scores.loc["ken9", "level"] == 0
    manual_only = document_scores(repo, "crvs", [FindingSource.MANUAL]).set_index("doc_id")
    assert manual_only.loc["ken10", "level"] == 2


def test_country_scores_current_and_all_cycles(repo):
    _setup(repo)
    repo.record_runs("ken10", ["crvs"], FindingSource.RULE, "v")
    current = country_scores(repo, "crvs").set_index("iso3")
    assert current.loc["KEN", "doc_id"] == "ken10"
    assert current.loc["KEN", "level_label"] == CommitmentLevel.NONE.label
    assert current.loc["OMN", "level_label"] == NO_CPD
    assert current.loc["TCD", "level_label"] == NOT_SCREENED
    cycles = country_scores(repo, "crvs", current_only=False)
    assert (cycles["iso3"] == "KEN").sum() == 2
