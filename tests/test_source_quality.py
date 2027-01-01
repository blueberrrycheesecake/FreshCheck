
import pytest

from app.schemas.evidence import (
    EvidenceRecord,
    EvidenceRetrievalResult,
)
from app.services.source_quality import (
    assess_evidence_source,
    assess_evidence_sources,
    assess_retrieval_results,
    classify_domain,
    extract_domain,
)


def make_evidence(
    url: str,
    evidence_id: str = "C1-E1",
    claim_id: str = "C1",
) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=evidence_id,
        claim_id=claim_id,
        source_url=url,
        source_title="Test source",
        snippet="Test evidence snippet.",
    )


def test_extract_domain():
    assert (
        extract_domain("https://www.microsoft.com/en-us/")
        == "microsoft.com"
    )


def test_extract_subdomain():
    assert (
        extract_domain("https://puppetmaster.uwm.edu/page")
        == "puppetmaster.uwm.edu"
    )


def test_reject_non_http_url():
    with pytest.raises(ValueError):
        extract_domain("ftp://example.com/file")


def test_reject_missing_hostname():
    with pytest.raises(ValueError):
        extract_domain("https:///some-page")


def test_classify_official_organization():
    category, _ = classify_domain("microsoft.com")
    assert category == "official_organization"


def test_classify_academic_institution_subdomain():
    category, _ = classify_domain("puppetmaster.uwm.edu")
    assert category == "academic_institution_hosted"


def test_classify_unknown_domain():
    category, reason = classify_domain("unlisted-example.org")

    assert category == "unknown"
    assert "not present" in reason.lower()


def test_prevent_domain_suffix_spoofing():
    category, _ = classify_domain("microsoft.com.attacker.example")
    assert category == "unknown"


def test_assess_evidence_source():
    evidence = make_evidence(
        "https://www.reuters.com/world/example"
    )

    assessment = assess_evidence_source(evidence)

    assert assessment.evidence_id == "C1-E1"
    assert assessment.claim_id == "C1"
    assert assessment.domain == "reuters.com"
    assert assessment.category == "news"
    assert assessment.requires_manual_review is True


def test_assess_multiple_sources():
    evidence = [
        make_evidence("https://www.microsoft.com/"),
        make_evidence("https://www.vedantu.com/"),
        make_evidence("https://unknown-example.org/"),
    ]

    assessments = assess_evidence_sources(evidence)

    assert len(assessments) == 3
    assert assessments[0].category == "official_organization"
    assert assessments[1].category == "educational"
    assert assessments[2].category == "unknown"


def test_empty_evidence_list():
    assert assess_evidence_sources([]) == []


def test_reject_non_list_input():
    with pytest.raises(TypeError):
        assess_evidence_sources("not a list")


def test_reject_invalid_evidence_item():
    with pytest.raises(TypeError):
        assess_evidence_sources(["not an evidence record"])


def test_assess_retrieval_results():
    evidence = [
        make_evidence(
            "https://www.microsoft.com/",
            "C1-E1",
            "C1",
        ),
        make_evidence(
            "https://www.reuters.com/",
            "C1-E2",
            "C1",
        ),
    ]

    retrieval_result = EvidenceRetrievalResult(
        claim_id="C1",
        query="Microsoft leadership",
        evidence=evidence,
        retrieval_status="success",
    )

    assessments = assess_retrieval_results([retrieval_result])

    assert len(assessments) == 2
    assert assessments[0].evidence_id == "C1-E1"
    assert assessments[1].evidence_id == "C1-E2"
    assert assessments[0].category == "official_organization"
    assert assessments[1].category == "news"


def test_assess_multiple_retrieval_results():
    first = EvidenceRetrievalResult(
        claim_id="C1",
        query="First claim",
        evidence=[
            make_evidence(
                "https://www.microsoft.com/",
                "C1-E1",
                "C1",
            )
        ],
        retrieval_status="success",
    )

    second = EvidenceRetrievalResult(
        claim_id="C2",
        query="Second claim",
        evidence=[
            make_evidence(
                "https://www.reuters.com/",
                "C2-E1",
                "C2",
            )
        ],
        retrieval_status="success",
    )

    assessments = assess_retrieval_results([first, second])

    assert len(assessments) == 2
    assert assessments[0].claim_id == "C1"
    assert assessments[1].claim_id == "C2"


def test_empty_retrieval_results():
    assert assess_retrieval_results([]) == []


def test_retrieval_without_evidence():
    result = EvidenceRetrievalResult(
        claim_id="C1",
        query="A query with no results",
        evidence=[],
        retrieval_status="no_results",
    )

    assert assess_retrieval_results([result]) == []


def test_reject_invalid_retrieval_result():
    with pytest.raises(TypeError):
        assess_retrieval_results(["invalid"])
