
from datetime import date, datetime, timezone

import pytest

from app.schemas.claims import Claim
from app.schemas.evidence import (
    EvidenceRecord,
    EvidenceRetrievalResult,
)
from app.schemas.verification import TemporalVerificationResult

from app.services.explanations import (
    explain_temporal_verification,
)


def make_claim():
    return Claim(
        claim_id="C1",
        original_span="Example Corporation's CEO is Jane Smith.",
        start_char=0,
        end_char=44,
        normalized_claim="Jane Smith is the CEO of Example Corporation.",
        subject="Jane Smith",
        relation="is CEO of",
        object="Example Corporation",
        claim_type="organizational_role",
        qualifiers=[],
    )


def make_evidence(
    evidence_id="C1-E1",
    claim_id="C1",
    published_at=None,
    updated_at=None,
    snippet="Example evidence snippet.",
):
    return EvidenceRecord(
        evidence_id=evidence_id,
        claim_id=claim_id,
        source_url="https://example.com/article",
        source_title="Example source",
        snippet=snippet,
        publisher_domain="example.com",
        published_at=published_at,
        updated_at=updated_at,
        retrieved_at=datetime.now(timezone.utc),
        source_type="unknown",
        rank=1,
    )


def make_retrieval_result(evidence=None, status="success"):
    return EvidenceRetrievalResult(
        claim_id="C1",
        query="Example Corporation CEO Jane Smith",
        evidence=evidence or [],
        retrieval_status=status,
    )


def make_verification(
    verdict="fresh",
    supporting=None,
    contradicting=None,
    confidence=0.85,
    status="completed",
):
    return TemporalVerificationResult(
        claim_id="C1",
        verdict=verdict,
        evaluation_date=date(2026, 12, 27),
        rationale="The supplied evidence supports this decision.",
        temporal_interpretation=(
            "The evidence was evaluated against the evaluation date."
        ),
        supporting_evidence_ids=supporting or [],
        contradicting_evidence_ids=contradicting or [],
        confidence=confidence,
        verification_status=status,
        model_name="test-model",
    )


def test_fresh_explanation_includes_supporting_evidence():

    claim = make_claim()
    evidence = make_evidence()

    result = explain_temporal_verification(
        claim,
        make_verification(
            verdict="fresh",
            supporting=["C1-E1"],
        ),
        make_retrieval_result([evidence]),
    )

    assert result.verdict == "fresh"
    assert result.claim_id == "C1"
    assert result.claim_text == (
        "Jane Smith is the CEO of Example Corporation."
    )
    assert len(result.supporting_evidence) == 1
    assert result.supporting_evidence[0].evidence_id == "C1-E1"
    assert result.supporting_evidence[0].role == "supporting"


def test_stale_explanation_includes_contradicting_evidence():

    result = explain_temporal_verification(
        make_claim(),
        make_verification(
            verdict="stale",
            contradicting=["C1-E1"],
        ),
        make_retrieval_result([make_evidence()]),
    )

    assert result.verdict == "stale"
    assert len(result.contradicting_evidence) == 1
    assert result.contradicting_evidence[0].role == "contradicting"


def test_unverifiable_explanation_contains_uncertainty_note():

    result = explain_temporal_verification(
        make_claim(),
        make_verification(
            verdict="unverifiable",
            status="insufficient_evidence",
        ),
        make_retrieval_result(
            evidence=[],
            status="no_results",
        ),
    )

    assert result.verdict == "unverifiable"
    assert result.uncertainty_notes
    assert any(
        "insufficient" in note.lower()
        for note in result.uncertainty_notes
    )


def test_missing_publication_and_update_dates_are_reported():

    result = explain_temporal_verification(
        make_claim(),
        make_verification(
            supporting=["C1-E1"],
        ),
        make_retrieval_result([make_evidence()]),
    )

    assert any(
        "publication and update dates" in note.lower()
        for note in result.uncertainty_notes
    )


def test_model_confidence_is_not_described_as_probability():

    result = explain_temporal_verification(
        make_claim(),
        make_verification(confidence=0.85),
        make_retrieval_result([make_evidence()]),
    )

    assert result.model_confidence == 0.85

    assert "not a calibrated probability" in (
        result.confidence_interpretation
    )


def test_missing_model_confidence_is_handled():

    result = explain_temporal_verification(
        make_claim(),
        make_verification(confidence=None),
        make_retrieval_result([make_evidence()]),
    )

    assert result.model_confidence is None
    assert "No model confidence score" in (
        result.confidence_interpretation
    )


def test_mismatched_claim_id_is_rejected():

    verification = make_verification()
    verification.claim_id = "C2"

    with pytest.raises(ValueError, match="Claim ID"):
        explain_temporal_verification(
            make_claim(),
            verification,
            make_retrieval_result([make_evidence()]),
        )


def test_unknown_evidence_reference_is_rejected():

    with pytest.raises(
        ValueError,
        match="not retrieved",
    ):
        explain_temporal_verification(
            make_claim(),
            make_verification(
                supporting=["C1-E999"],
            ),
            make_retrieval_result([make_evidence()]),
        )


def test_evidence_for_another_claim_is_rejected():

    wrong_evidence = make_evidence(
        evidence_id="C2-E1",
        claim_id="C2",
    )

    with pytest.raises(
        ValueError,
        match="another claim",
    ):
        explain_temporal_verification(
            make_claim(),
            make_verification(),
            make_retrieval_result([wrong_evidence]),
        )


def test_duplicate_evidence_ids_are_rejected():

    evidence = [
        make_evidence(evidence_id="C1-E1"),
        make_evidence(evidence_id="C1-E1"),
    ]

    with pytest.raises(
        ValueError,
        match="duplicate evidence IDs",
    ):
        explain_temporal_verification(
            make_claim(),
            make_verification(),
            make_retrieval_result(evidence),
        )


def test_normalization_uncertainty_preserves_original_claim_text():

    claim = make_claim()
    claim.normalization_uncertain = True

    result = explain_temporal_verification(
        claim,
        make_verification(),
        make_retrieval_result([make_evidence()]),
    )

    assert result.claim_text == claim.original_span


def test_retrieval_error_is_reported():

    result = explain_temporal_verification(
        make_claim(),
        make_verification(
            verdict="unverifiable",
            status="retrieval_error",
        ),
        make_retrieval_result(
            evidence=[],
            status="error",
        ),
    )

    assert any(
        "retrieval failed" in note.lower()
        for note in result.uncertainty_notes
    )
