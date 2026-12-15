from cpd_intel.domain import CommitmentLevel, FindingSource, KeywordHit, Section
from cpd_intel.llm import LLMClassifier, RuleBasedClassifier


def hit(section=Section.PRIORITIES, output="Output 3", text=None) -> KeywordHit:
    return KeywordHit(
        doc_id="d1",
        theme_id="crvs",
        outcome_id="crvs_system",
        terms=("civil registration",),
        paragraph_index=4,
        page=7,
        paragraph_number="23",
        section=section,
        output_label=output,
        support_types=("digitalization",),
        text=text
        or "Context sentence here. UNFPA will support digitization of civil registration. More text.",
    )


def test_rule_levels(codebook):
    rc = RuleBasedClassifier(codebook)
    assert rc.classify(hit(Section.RESULTS_FRAMEWORK)).level is CommitmentLevel.INDICATOR
    assert rc.classify(hit(Section.PRIORITIES)).level is CommitmentLevel.ACTIVITY
    assert rc.classify(hit(Section.RATIONALE, output=None)).level is CommitmentLevel.BACKGROUND
    f = rc.classify(hit())
    assert f.quote == "UNFPA will support digitization of civil registration."
    assert f.source is FindingSource.RULE


class FakeClient:
    model = "fake-model"

    def __init__(self, response):
        self.response = response
        self.calls = 0

    def structured(self, **kwargs):
        self.calls += 1
        assert "<paragraph>" in kwargs["user"]
        return self.response

    def text(self, **kwargs):
        return "answer"


def test_llm_classifier_uses_model_judgement_and_cache(codebook, repo):
    client = FakeClient(
        {
            "is_relevant": True,
            "outcome_id": "crvs_system",
            "level": "INDICATOR",
            "support_types": ["digitalization", "bogus"],
            "quote": "UNFPA will support digitization of civil registration",
            "rationale": "commitment",
            "confidence": 0.9,
        }
    )
    clf = LLMClassifier(client, codebook, repo)
    f1 = clf.classify(hit())
    f2 = clf.classify(hit())
    assert client.calls == 1  # second call served from cache
    assert f1 == f2
    assert f1.level is CommitmentLevel.INDICATOR and f1.support_types == ("digitalization",)
    assert f1.model == "fake-model" and f1.confidence == 0.9


def test_llm_false_positive_dropped(codebook):
    client = FakeClient(
        {
            "is_relevant": False,
            "outcome_id": "crvs_system",
            "level": "NONE",
            "support_types": [],
            "quote": "",
            "rationale": "refugees",
            "confidence": 0.8,
        }
    )
    assert LLMClassifier(client, codebook).classify(hit()) is None


def test_llm_fabricated_quote_is_replaced(codebook):
    client = FakeClient(
        {
            "is_relevant": True,
            "outcome_id": "crvs_system",
            "level": "ACTIVITY",
            "support_types": [],
            "quote": "This sentence is not in the paragraph",
            "rationale": "",
            "confidence": 0.95,
        }
    )
    f = LLMClassifier(client, codebook).classify(hit())
    assert f.quote == "UNFPA will support digitization of civil registration."
    assert f.confidence <= 0.5


def test_llm_invalid_output_falls_back_to_rules(codebook):
    f = LLMClassifier(FakeClient({"unexpected": 1}), codebook).classify(hit())
    assert f is not None and f.source is FindingSource.RULE
