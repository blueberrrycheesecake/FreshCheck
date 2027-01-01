
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.claims import Claim
from app.schemas.evidence import EvidenceRecord, EvidenceRetrievalResult
from app.schemas.verification import TemporalVerificationResult
from app.services.source_quality import SourceAssessment


class EvidenceExplanation(BaseModel):
    """A concise, traceable representation of one evidence record."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    title: str
    url: str
    snippet: str
    publisher_domain: Optional[str] = None
    source_category: Optional[str] = None
    classification_reason: Optional[str] = None
    published_at: Optional[str] = None
    updated_at: Optional[str] = None
    retrieved_at: str
    role: str


class ClaimExplanation(BaseModel):
    """Human-readable explanation of a temporal verification result."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    claim_text: str
    verdict: str
    evaluation_date: str

    explanation: str
    temporal_interpretation: str

    supporting_evidence: list[EvidenceExplanation] = Field(
        default_factory=list
    )
    contradicting_evidence: list[EvidenceExplanation] = Field(
        default_factory=list
    )

    uncertainty_notes: list[str] = Field(default_factory=list)

    model_confidence: Optional[float] = None
    confidence_interpretation: str

    verification_status: str


def _format_datetime(value) -> Optional[str]:
    """Convert a date or datetime into an ISO-formatted string."""

    if value is None:
        return None

    return value.isoformat()


def _build_evidence_explanation(
    evidence: EvidenceRecord,
    role: str,
    assessment: Optional[SourceAssessment] = None,
) -> EvidenceExplanation:
    """Create an explanation record without changing the evidence."""

    return EvidenceExplanation(
        evidence_id=evidence.evidence_id,
        title=evidence.source_title,
        url=str(evidence.source_url),
        snippet=evidence.snippet,
        publisher_domain=evidence.publisher_domain,
        source_category=(
            assessment.category if assessment else None
        ),
        classification_reason=(
            assessment.classification_reason if assessment else None
        ),
        published_at=_format_datetime(evidence.published_at),
        updated_at=_format_datetime(evidence.updated_at),
        retrieved_at=evidence.retrieved_at.isoformat(),
        role=role,
    )


def _confidence_interpretation(
    confidence: Optional[float],
) -> str:
    """
    Describe the model-reported confidence without treating it
    as a calibrated probability of correctness.
    """

    if confidence is None:
        return (
            "No model confidence score was provided. "
            "The system does not assign a probability of correctness."
        )

    return (
        f"The model reported a confidence score of {confidence:.2f}. "
        "This is a model-reported score, not a calibrated probability "
        "that the claim is correct or temporally valid."
    )


def _build_uncertainty_notes(
    verification: TemporalVerificationResult,
    retrieval_result: EvidenceRetrievalResult,
    assessments: dict[str, SourceAssessment],
    referenced_evidence: list[EvidenceRecord],
) -> list[str]:

    notes = []

    if verification.verification_status == "insufficient_evidence":
        notes.append(
            "The available evidence was insufficient to establish "
            "the claim's temporal validity."
        )

    if verification.verification_status == "retrieval_error":
        notes.append(
            "Evidence retrieval failed. The verdict should not be "
            "interpreted as a successful evidence-based verification."
        )

    if retrieval_result.retrieval_status == "no_results":
        notes.append(
            "The retrieval process returned no search results."
        )

    if retrieval_result.retrieval_status == "error":
        notes.append(
            "The retrieval process reported an error."
        )

    if not referenced_evidence:
        notes.append(
            "No evidence records were referenced by the verification result."
        )

    missing_dates = [
        evidence.evidence_id
        for evidence in referenced_evidence
        if evidence.published_at is None
        and evidence.updated_at is None
    ]

    if missing_dates:
        notes.append(
            "Publication and update dates were unavailable for "
            "these evidence records: "
            + ", ".join(missing_dates)
            + "."
        )

    unreviewed_sources = [
        evidence.evidence_id
        for evidence in referenced_evidence
        if evidence.evidence_id not in assessments
    ]

    if unreviewed_sources:
        notes.append(
            "No source-quality assessment was supplied for: "
            + ", ".join(unreviewed_sources)
            + "."
        )

    manually_reviewed = [
        evidence.evidence_id
        for evidence in referenced_evidence
        if (
            evidence.evidence_id in assessments
            and assessments[evidence.evidence_id].requires_manual_review
        )
    ]

    if manually_reviewed:
        notes.append(
            "These source classifications require manual review: "
            + ", ".join(manually_reviewed)
            + "."
        )

    if verification.verdict == "unverifiable":
        notes.append(
            "Unverifiable means the available evidence did not support "
            "a sufficiently reliable temporal decision. It does not "
            "mean the claim is false."
        )

    return notes


def explain_temporal_verification(
    claim: Claim,
    verification: TemporalVerificationResult,
    retrieval_result: EvidenceRetrievalResult,
    source_assessments: Optional[list[SourceAssessment]] = None,
) -> ClaimExplanation:
    """
    Build an evidence-grounded explanation for a temporal verdict.

    This function does not perform verification or modify the verdict.
    It only explains the existing verification result.
    """

    if claim.claim_id != verification.claim_id:
        raise ValueError(
            "Claim ID does not match the verification result."
        )

    if claim.claim_id != retrieval_result.claim_id:
        raise ValueError(
            "Claim ID does not match the retrieval result."
        )

    if verification.verdict not in {
        "fresh",
        "stale",
        "unverifiable",
    }:
        raise ValueError("Unsupported verification verdict.")

    evidence_by_id = {}

    for evidence in retrieval_result.evidence:
        if evidence.claim_id != claim.claim_id:
            raise ValueError(
                "Retrieval result contains evidence for another claim."
            )

        if evidence.evidence_id in evidence_by_id:
            raise ValueError(
                "Retrieval result contains duplicate evidence IDs."
            )

        evidence_by_id[evidence.evidence_id] = evidence

    assessment_by_id = {}

    for assessment in source_assessments or []:
        if assessment.claim_id != claim.claim_id:
            raise ValueError(
                "Source assessment belongs to another claim."
            )

        if assessment.evidence_id not in evidence_by_id:
            raise ValueError(
                "Source assessment references unknown evidence."
            )

        if assessment.evidence_id in assessment_by_id:
            raise ValueError(
                "Duplicate source assessment for an evidence record."
            )

        assessment_by_id[assessment.evidence_id] = assessment

    supporting_ids = verification.supporting_evidence_ids
    contradicting_ids = verification.contradicting_evidence_ids

    if len(supporting_ids) != len(set(supporting_ids)):
        raise ValueError("Duplicate supporting evidence IDs.")

    if len(contradicting_ids) != len(set(contradicting_ids)):
        raise ValueError("Duplicate contradicting evidence IDs.")

    all_referenced_ids = supporting_ids + contradicting_ids

    if len(all_referenced_ids) != len(set(all_referenced_ids)):
        raise ValueError(
            "An evidence record cannot be both supporting and contradicting."
        )

    unknown_ids = [
        evidence_id
        for evidence_id in all_referenced_ids
        if evidence_id not in evidence_by_id
    ]

    if unknown_ids:
        raise ValueError(
            "Verification references evidence that was not retrieved: "
            + ", ".join(unknown_ids)
        )

    supporting_evidence = [
        _build_evidence_explanation(
            evidence_by_id[evidence_id],
            "supporting",
            assessment_by_id.get(evidence_id),
        )
        for evidence_id in supporting_ids
    ]

    contradicting_evidence = [
        _build_evidence_explanation(
            evidence_by_id[evidence_id],
            "contradicting",
            assessment_by_id.get(evidence_id),
        )
        for evidence_id in contradicting_ids
    ]

    referenced_evidence = [
        evidence_by_id[evidence_id]
        for evidence_id in all_referenced_ids
    ]

    if verification.verdict == "fresh":
        explanation = (
            "The claim was classified as fresh because the temporal "
            "verification step identified evidence supporting its "
            "validity as of the evaluation date. This verdict is based "
            "on the supplied evidence and its interpretation."
        )

    elif verification.verdict == "stale":
        explanation = (
            "The claim was classified as stale because the temporal "
            "verification step identified evidence contradicting its "
            "continued validity as of the evaluation date."
        )

    else:
        explanation = (
            "The claim was classified as unverifiable because the "
            "available evidence did not establish a sufficiently "
            "reliable temporal conclusion."
        )

    uncertainty_notes = _build_uncertainty_notes(
        verification=verification,
        retrieval_result=retrieval_result,
        assessments=assessment_by_id,
        referenced_evidence=referenced_evidence,
    )

    return ClaimExplanation(
        claim_id=claim.claim_id,
        claim_text=(
            claim.normalized_claim
            if (
                claim.normalized_claim
                and not claim.normalization_uncertain
            )
            else claim.original_span
        ),
        verdict=verification.verdict,
        evaluation_date=verification.evaluation_date.isoformat(),
        explanation=explanation,
        temporal_interpretation=verification.temporal_interpretation,
        supporting_evidence=supporting_evidence,
        contradicting_evidence=contradicting_evidence,
        uncertainty_notes=uncertainty_notes,
        model_confidence=verification.confidence,
        confidence_interpretation=_confidence_interpretation(
            verification.confidence
        ),
        verification_status=verification.verification_status,
    )
