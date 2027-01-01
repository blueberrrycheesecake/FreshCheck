
from datetime import date

import pytest

from app.schemas.verification import TemporalVerificationResult

from app.services.aggregation import (
    aggregate_document_results,
    DocumentAggregationError,
)


def make_result(claim_id, verdict):
    return TemporalVerificationResult(
        claim_id=claim_id,
        verdict=verdict,
        evaluation_date=date(2026, 12, 27),
        rationale="Test verification rationale.",
        temporal_interpretation="Test temporal interpretation.",
        supporting_evidence_ids=(
            ["E1"] if verdict == "fresh" else []
        ),
        contradicting_evidence_ids=(
            ["E1"] if verdict == "stale" else []
        ),
        confidence=0.85,
        verification_status=(
            "insufficient_evidence"
            if verdict == "unverifiable"
            else "completed"
        ),
        model_name="test-model",
    )


def test_aggregates_mixed_claim_verdicts():

    results = [
        make_result("C1", "fresh"),
        make_result("C2", "fresh"),
        make_result("C3", "stale"),
        make_result("C4", "unverifiable"),
    ]

    summary = aggregate_document_results(results)

    assert summary.total_claims == 4
    assert summary.fresh_count == 2
    assert summary.stale_count == 1
    assert summary.unverifiable_count == 1

    assert summary.evidence_coverage == 0.75
    assert summary.freshness_among_decided == pytest.approx(0.6667)
    assert summary.unverifiable_rate == 0.25

    assert summary.overall_status == "partially_decided"


def test_all_fresh_claims():

    results = [
        make_result("C1", "fresh"),
        make_result("C2", "fresh"),
    ]

    summary = aggregate_document_results(results)

    assert summary.fresh_count == 2
    assert summary.stale_count == 0
    assert summary.unverifiable_count == 0

    assert summary.evidence_coverage == 1.0
    assert summary.freshness_among_decided == 1.0
    assert summary.unverifiable_rate == 0.0
    assert summary.overall_status == "fully_decided"


def test_all_stale_claims():

    results = [
        make_result("C1", "stale"),
        make_result("C2", "stale"),
    ]

    summary = aggregate_document_results(results)

    assert summary.fresh_count == 0
    assert summary.stale_count == 2
    assert summary.freshness_among_decided == 0.0
    assert summary.overall_status == "fully_decided"


def test_all_unverifiable_claims():

    results = [
        make_result("C1", "unverifiable"),
        make_result("C2", "unverifiable"),
    ]

    summary = aggregate_document_results(results)

    assert summary.evidence_coverage == 0.0
    assert summary.freshness_among_decided is None
    assert summary.unverifiable_rate == 1.0
    assert summary.overall_status == "insufficient_evidence"


def test_empty_results():

    summary = aggregate_document_results([])

    assert summary.total_claims == 0
    assert summary.fresh_count == 0
    assert summary.stale_count == 0
    assert summary.unverifiable_count == 0

    assert summary.freshness_among_decided is None
    assert summary.overall_status == "no_claims"


def test_duplicate_claim_ids_are_rejected():

    results = [
        make_result("C1", "fresh"),
        make_result("C1", "stale"),
    ]

    with pytest.raises(
        DocumentAggregationError,
        match="Duplicate claim IDs",
    ):
        aggregate_document_results(results)


def test_different_evaluation_dates_are_rejected():

    first = make_result("C1", "fresh")

    second = make_result("C2", "stale")
    second.evaluation_date = date(2026, 12, 28)

    with pytest.raises(
        DocumentAggregationError,
        match="same evaluation date",
    ):
        aggregate_document_results([first, second])


def test_non_list_input_is_rejected():

    with pytest.raises(
        DocumentAggregationError,
        match="must be supplied as a list",
    ):
        aggregate_document_results(None)


def test_claim_verdicts_are_preserved():

    results = [
        make_result("C1", "fresh"),
        make_result("C2", "stale"),
        make_result("C3", "unverifiable"),
    ]

    summary = aggregate_document_results(results)

    assert summary.claim_verdicts == {
        "C1": "fresh",
        "C2": "stale",
        "C3": "unverifiable",
    }
