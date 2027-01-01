
from collections import Counter

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.verification import TemporalVerificationResult


class DocumentAggregationResult(BaseModel):
    """Document-level summary of claim freshness verification."""

    model_config = ConfigDict(extra="forbid")

    total_claims: int = Field(ge=0)

    fresh_count: int = Field(ge=0)
    stale_count: int = Field(ge=0)
    unverifiable_count: int = Field(ge=0)

    evidence_coverage: float = Field(ge=0, le=1)
    freshness_among_decided: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )
    unverifiable_rate: float = Field(ge=0, le=1)

    overall_status: str

    evaluation_date: str

    claim_verdicts: dict[str, str] = Field(default_factory=dict)


class DocumentAggregationError(ValueError):
    """Raised when claim verification results cannot be aggregated."""


def aggregate_document_results(
    verification_results: list[TemporalVerificationResult],
) -> DocumentAggregationResult:
    """
    Aggregate claim-level temporal verification results.

    Freshness is calculated only among claims with a decided
    verdict (fresh or stale).

    Unverifiable claims are excluded from that calculation.

    This function does not determine factual correctness.
    """

    if not isinstance(verification_results, list):
        raise DocumentAggregationError(
            "Verification results must be supplied as a list."
        )

    total_claims = len(verification_results)

    if total_claims == 0:
        return DocumentAggregationResult(
            total_claims=0,
            fresh_count=0,
            stale_count=0,
            unverifiable_count=0,
            evidence_coverage=0.0,
            freshness_among_decided=None,
            unverifiable_rate=0.0,
            overall_status="no_claims",
            evaluation_date="",
            claim_verdicts={},
        )

    claim_ids = [
        result.claim_id
        for result in verification_results
    ]

    if len(claim_ids) != len(set(claim_ids)):
        raise DocumentAggregationError(
            "Duplicate claim IDs found in verification results."
        )

    evaluation_dates = {
        result.evaluation_date
        for result in verification_results
    }

    if len(evaluation_dates) != 1:
        raise DocumentAggregationError(
            "All verification results must use the same evaluation date."
        )

    counts = Counter(
        result.verdict
        for result in verification_results
    )

    fresh_count = counts.get("fresh", 0)
    stale_count = counts.get("stale", 0)
    unverifiable_count = counts.get("unverifiable", 0)

    decided_count = fresh_count + stale_count

    evidence_coverage = decided_count / total_claims

    freshness_among_decided = (
        fresh_count / decided_count
        if decided_count > 0
        else None
    )

    unverifiable_rate = unverifiable_count / total_claims

    if decided_count == 0:
        overall_status = "insufficient_evidence"

    elif unverifiable_count == 0:
        overall_status = "fully_decided"

    else:
        overall_status = "partially_decided"

    claim_verdicts = {
        result.claim_id: result.verdict
        for result in verification_results
    }

    return DocumentAggregationResult(
        total_claims=total_claims,
        fresh_count=fresh_count,
        stale_count=stale_count,
        unverifiable_count=unverifiable_count,
        evidence_coverage=round(evidence_coverage, 4),
        freshness_among_decided=(
            round(freshness_among_decided, 4)
            if freshness_among_decided is not None
            else None
        ),
        unverifiable_rate=round(unverifiable_rate, 4),
        overall_status=overall_status,
        evaluation_date=next(iter(evaluation_dates)).isoformat(),
        claim_verdicts=claim_verdicts,
    )
