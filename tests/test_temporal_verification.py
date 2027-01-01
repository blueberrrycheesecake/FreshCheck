
from datetime import date, datetime, timezone

import pytest

from app.schemas.claims import Claim
from app.schemas.evidence import (
    EvidenceRecord,
    EvidenceRetrievalResult,
)
from app.schemas.verification import TemporalVerificationDraft

from app.services import temporal_verify as temporal_module
from app.services.temporal_verify import (
    verify_claim_temporally,
    TemporalVerificationError,
)


def make_claim():
    return Claim(
        claim_id="C1",
        original_span="Example Corporation's CEO is Jane Smith.",
        start_char=0,
        end_char=44,
        normalized_claim=(
            "Jane Smith is the CEO of Example Corporation."
        ),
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
        updated_at=None,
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


def make_draft(
    verdict="fresh",
    supporting=None,
    contradicting=None,
):
    return TemporalVerificationDraft(
        verdict=verdict,
        rationale="The supplied evidence supports this decision.",
        temporal_interpretation=(
            "The evidence was evaluated against the evaluation date."
        ),
        supporting_evidence_ids=supporting or [],
        contradicting_evidence_ids=contradicting or [],
        confidence=0.85,
    )


def mock_llm(monkeypatch, draft):
    monkeypatch.setattr(
        temporal_module,
        "generate_structured",
        lambda prompt, response_model: draft,
    )


def test_fresh_verdict_with_supporting_evidence(monkeypatch):

    mock_llm(
        monkeypatch,
        make_draft(
            verdict="fresh",
            supporting=["C1-E1"],
        ),
    )

    result = verify_claim_temporally(
        make_claim(),
        make_retrieval_result([make_evidence()]),
        evaluation_date=date(2026, 12, 27),
    )

    assert result.verdict == "fresh"
    assert result.claim_id == "C1"
    assert result.evaluation_date == date(2026, 12, 27)
    assert result.supporting_evidence_ids == ["C1-E1"]
    assert result.verification_status == "completed"


def test_stale_verdict_with_contradicting_evidence(monkeypatch):

    mock_llm(
        monkeypatch,
        make_draft(
            verdict="stale",
            contradicting=["C1-E1"],
        ),
    )

    result = verify_claim_temporally(
        make_claim(),
        make_retrieval_result([make_evidence()]),
        evaluation_date=date(2026, 12, 27),
    )

    assert result.verdict == "stale"
    assert result.contradicting_evidence_ids == ["C1-E1"]


def test_old_evidence_without_proof_of_change_is_unverifiable(
    monkeypatch,
):

    old_evidence = make_evidence(
        published_at=datetime(
            2020, 1, 1, tzinfo=timezone.utc
        ),
        snippet="A historical article mentioning Jane Smith.",
    )

    mock_llm(
        monkeypatch,
        make_draft(
            verdict="unverifiable",
        ),
    )

    result = verify_claim_temporally(
        make_claim(),
        make_retrieval_result([old_evidence]),
        evaluation_date=date(2026, 12, 27),
    )

    assert result.verdict == "unverifiable"


def test_conflicting_evidence_can_return_unverifiable(monkeypatch):

    evidence = [
        make_evidence(
            evidence_id="C1-E1",
            snippet="Source A says Jane Smith is the CEO.",
        ),
        make_evidence(
            evidence_id="C1-E2",
            snippet="Source B says Jane Smith left the position.",
        ),
    ]

    mock_llm(
        monkeypatch,
        make_draft(
            verdict="unverifiable",
            supporting=["C1-E1"],
            contradicting=["C1-E2"],
        ),
    )

    result = verify_claim_temporally(
        make_claim(),
        make_retrieval_result(evidence),
        evaluation_date=date(2026, 12, 27),
    )

    assert result.verdict == "unverifiable"
    assert result.supporting_evidence_ids == ["C1-E1"]
    assert result.contradicting_evidence_ids == ["C1-E2"]


def test_no_evidence_returns_unverifiable_without_llm(monkeypatch):

    def unexpected_llm_call(prompt, response_model):
        pytest.fail("LLM should not be called when no evidence exists.")

    monkeypatch.setattr(
        temporal_module,
        "generate_structured",
        unexpected_llm_call,
    )

    result = verify_claim_temporally(
        make_claim(),
        make_retrieval_result(
            evidence=[],
            status="no_results",
        ),
        evaluation_date=date(2026, 12, 27),
    )

    assert result.verdict == "unverifiable"
    assert result.verification_status == "insufficient_evidence"


def test_retrieval_failure_returns_unverifiable_without_llm(
    monkeypatch,
):

    def unexpected_llm_call(prompt, response_model):
        pytest.fail("LLM should not be called after retrieval failure.")

    monkeypatch.setattr(
        temporal_module,
        "generate_structured",
        unexpected_llm_call,
    )

    result = verify_claim_temporally(
        make_claim(),
        make_retrieval_result(
            evidence=[],
            status="error",
        ),
        evaluation_date=date(2026, 12, 27),
    )

    assert result.verdict == "unverifiable"
    assert result.verification_status == "retrieval_error"


def test_nonexistent_evidence_id_is_rejected(monkeypatch):

    mock_llm(
        monkeypatch,
        make_draft(
            verdict="fresh",
            supporting=["C1-E999"],
        ),
    )

    with pytest.raises(
        TemporalVerificationError,
        match="not supplied",
    ):
        verify_claim_temporally(
            make_claim(),
            make_retrieval_result([make_evidence()]),
            evaluation_date=date(2026, 12, 27),
        )


def test_fresh_verdict_without_supporting_evidence_is_rejected(
    monkeypatch,
):

    mock_llm(
        monkeypatch,
        make_draft(verdict="fresh"),
    )

    with pytest.raises(
        TemporalVerificationError,
        match="supporting evidence",
    ):
        verify_claim_temporally(
            make_claim(),
            make_retrieval_result([make_evidence()]),
            evaluation_date=date(2026, 12, 27),
        )


def test_stale_verdict_without_contradicting_evidence_is_rejected(
    monkeypatch,
):

    mock_llm(
        monkeypatch,
        make_draft(verdict="stale"),
    )

    with pytest.raises(
        TemporalVerificationError,
        match="contradicting or expiry evidence",
    ):
        verify_claim_temporally(
            make_claim(),
            make_retrieval_result([make_evidence()]),
            evaluation_date=date(2026, 12, 27),
        )


def test_evidence_belonging_to_another_claim_is_rejected(
    monkeypatch,
):

    mock_llm(
        monkeypatch,
        make_draft(
            verdict="fresh",
            supporting=["C2-E1"],
        ),
    )

    wrong_evidence = make_evidence(
        evidence_id="C2-E1",
        claim_id="C2",
    )

    with pytest.raises(
        TemporalVerificationError,
        match="belongs to another claim",
    ):
        verify_claim_temporally(
            make_claim(),
            make_retrieval_result([wrong_evidence]),
            evaluation_date=date(2026, 12, 27),
        )


from app.schemas.verification import (
    TemporalVerificationBatchResponse,
    TemporalVerificationBatchItemDraft,
)
from app.services.temporal_verify import (
    verify_claims_temporally,
)


def make_second_claim():
    return Claim(
        claim_id="C2",
        original_span="Example Corporation was founded in 1990.",
        start_char=45,
        end_char=87,
        normalized_claim="Example Corporation was founded in 1990.",
        subject="Example Corporation",
        relation="was founded in",
        object="1990",
        claim_type="historical_event",
        qualifiers=[],
    )


def make_batch_item(
    claim_id,
    verdict="fresh",
    supporting=None,
    contradicting=None,
):
    return TemporalVerificationBatchItemDraft(
        claim_id=claim_id,
        verdict=verdict,
        rationale="The supplied evidence supports this decision.",
        temporal_interpretation=(
            "Evidence was evaluated against the evaluation date."
        ),
        supporting_evidence_ids=supporting or [],
        contradicting_evidence_ids=contradicting or [],
        confidence=0.85,
    )


def test_batch_verification_uses_one_llm_call(monkeypatch):

    claims = [make_claim(), make_second_claim()]

    retrievals = [
        make_retrieval_result([
            make_evidence("C1-E1", "C1")
        ]),
        EvidenceRetrievalResult(
            claim_id="C2",
            query="Example Corporation founding",
            evidence=[
                EvidenceRecord(
                    evidence_id="C2-E1",
                    claim_id="C2",
                    source_url="https://example.com/history",
                    source_title="Company history",
                    snippet="Example Corporation was founded in 1990.",
                    publisher_domain="example.com",
                    published_at=None,
                    updated_at=None,
                    retrieved_at=datetime.now(timezone.utc),
                    source_type="unknown",
                    rank=1,
                )
            ],
            retrieval_status="success",
        ),
    ]

    calls = []

    def fake_llm(prompt, response_model):
        calls.append(prompt)

        assert response_model == TemporalVerificationBatchResponse

        return TemporalVerificationBatchResponse(
            results=[
                make_batch_item("C1", supporting=["C1-E1"]),
                make_batch_item("C2", supporting=["C2-E1"]),
            ]
        )

    monkeypatch.setattr(
        temporal_module,
        "generate_structured",
        fake_llm,
    )

    results = verify_claims_temporally(
        claims,
        retrievals,
        evaluation_date=date(2026, 12, 27),
    )

    assert len(calls) == 1
    assert len(results) == 2
    assert [item.claim_id for item in results] == ["C1", "C2"]
    assert all(item.verdict == "fresh" for item in results)


def test_batch_verification_handles_missing_evidence_locally(
    monkeypatch,
):

    def fake_llm(prompt, response_model):
        return TemporalVerificationBatchResponse(
            results=[
                make_batch_item("C1", supporting=["C1-E1"])
            ]
        )

    monkeypatch.setattr(
        temporal_module,
        "generate_structured",
        fake_llm,
    )

    claims = [make_claim(), make_second_claim()]

    retrievals = [
        make_retrieval_result([make_evidence()])
    ]

    results = verify_claims_temporally(
        claims,
        retrievals,
        evaluation_date=date(2026, 12, 27),
    )

    assert len(results) == 2
    assert results[0].verdict == "fresh"
    assert results[1].verdict == "unverifiable"
    assert results[1].verification_status == "retrieval_error"


def test_batch_rejects_cross_claim_evidence_reference(monkeypatch):

    claims = [make_claim(), make_second_claim()]

    retrievals = [
        make_retrieval_result([make_evidence()]),
        EvidenceRetrievalResult(
            claim_id="C2",
            query="Example Corporation founding",
            evidence=[
                EvidenceRecord(
                    evidence_id="C2-E1",
                    claim_id="C2",
                    source_url="https://example.com/history",
                    source_title="Company history",
                    snippet="Example Corporation was founded in 1990.",
                    publisher_domain="example.com",
                    published_at=None,
                    updated_at=None,
                    retrieved_at=datetime.now(timezone.utc),
                    source_type="unknown",
                    rank=1,
                )
            ],
            retrieval_status="success",
        ),
    ]

    monkeypatch.setattr(
        temporal_module,
        "generate_structured",
        lambda prompt, response_model: (
            TemporalVerificationBatchResponse(
                results=[
                    make_batch_item("C1", supporting=["C2-E1"]),
                    make_batch_item("C2", supporting=["C2-E1"]),
                ]
            )
        ),
    )

    with pytest.raises(
        TemporalVerificationError,
        match="not supplied",
    ):
        verify_claims_temporally(
            claims,
            retrievals,
            evaluation_date=date(2026, 12, 27),
        )


def test_batch_rejects_missing_claim_result(monkeypatch):

    claims = [make_claim(), make_second_claim()]

    retrievals = [
        make_retrieval_result([make_evidence()]),
        EvidenceRetrievalResult(
            claim_id="C2",
            query="Example Corporation founding",
            evidence=[
                EvidenceRecord(
                    evidence_id="C2-E1",
                    claim_id="C2",
                    source_url="https://example.com/history",
                    source_title="Company history",
                    snippet="Example Corporation was founded in 1990.",
                    publisher_domain="example.com",
                    published_at=None,
                    updated_at=None,
                    retrieved_at=datetime.now(timezone.utc),
                    source_type="unknown",
                    rank=1,
                )
            ],
            retrieval_status="success",
        ),
    ]

    monkeypatch.setattr(
        temporal_module,
        "generate_structured",
        lambda prompt, response_model: (
            TemporalVerificationBatchResponse(
                results=[
                    make_batch_item("C1", supporting=["C1-E1"])
                ]
            )
        ),
    )

    with pytest.raises(
        TemporalVerificationError,
        match="missing, duplicate or unexpected",
    ):
        verify_claims_temporally(
            claims,
            retrievals,
            evaluation_date=date(2026, 12, 27),
        )
