
import json
import logging
from datetime import date
from typing import Optional

from pydantic import ValidationError

from app.config import settings
from app.schemas.claims import Claim
from app.schemas.evidence import EvidenceRetrievalResult
from app.schemas.verification import (
    TemporalVerificationDraft,
    TemporalVerificationResult,
    TemporalVerificationBatchResponse,
)
from app.services.llm_client import (
    generate_structured,
    LLMResponseError,
)
from app.services.source_quality import SourceAssessment


logger = logging.getLogger("freshcheck.temporal_verify")


class TemporalVerificationError(Exception):
    """Raised when temporal verification cannot be completed."""


def _get_claim_text(claim: Claim) -> str:
    """Return the best available representation of a claim."""

    if claim.normalized_claim and not claim.normalization_uncertain:
        return claim.normalized_claim

    return claim.original_span


def _build_evidence_context(
    retrieval_result: EvidenceRetrievalResult,
    source_assessments: list[SourceAssessment],
) -> list[dict]:
    """Build the evidence context supplied to the LLM."""

    assessments_by_id = {
        assessment.evidence_id: assessment
        for assessment in source_assessments
    }

    context = []

    for evidence in retrieval_result.evidence:
        assessment = assessments_by_id.get(evidence.evidence_id)

        context.append({
            "evidence_id": evidence.evidence_id,
            "source_title": evidence.source_title,
            "source_url": str(evidence.source_url),
            "snippet": evidence.snippet,
            "publisher_domain": evidence.publisher_domain,
            "source_type": evidence.source_type,
            "published_at": (
                evidence.published_at.isoformat()
                if evidence.published_at else None
            ),
            "updated_at": (
                evidence.updated_at.isoformat()
                if evidence.updated_at else None
            ),
            "retrieved_at": evidence.retrieved_at.isoformat(),
            "source_assessment": (
                assessment.model_dump(mode="json")
                if assessment else None
            ),
        })

    return context


def _validate_evidence_references(
    draft: TemporalVerificationDraft,
    available_evidence_ids: set[str],
) -> None:
    """Reject evidence references that were not present in the input."""

    supporting = draft.supporting_evidence_ids
    contradicting = draft.contradicting_evidence_ids

    all_references = supporting + contradicting

    if len(all_references) != len(set(all_references)):
        raise TemporalVerificationError(
            "The model returned duplicate evidence references."
        )

    invalid_references = set(all_references) - available_evidence_ids

    if invalid_references:
        raise TemporalVerificationError(
            "The model referenced evidence that was not supplied: "
            + ", ".join(sorted(invalid_references))
        )

    if draft.verdict == "fresh" and not supporting:
        raise TemporalVerificationError(
            "A fresh verdict requires supporting evidence."
        )

    if draft.verdict == "stale" and not contradicting:
        raise TemporalVerificationError(
            "A stale verdict requires contradicting or expiry evidence."
        )


def _build_prompt(
    claim: Claim,
    evidence_context: list[dict],
    evaluation_date: date,
) -> str:
    """Construct the temporal verification prompt."""

    claim_text = _get_claim_text(claim)

    return f"""
You are the temporal verification component of FreshCheck.

Your task is to determine whether the supplied factual claim
was valid on the specified evaluation date.

CLAIM

Claim ID: {claim.claim_id}

Original text:
{claim.original_span}

Normalized claim:
{claim_text}

Subject: {claim.subject}
Relation: {claim.relation}
Object: {claim.object}
Claim type: {claim.claim_type}
Qualifiers: {json.dumps(claim.qualifiers, ensure_ascii=False)}

EVALUATION DATE

{evaluation_date.isoformat()}

EVIDENCE

{json.dumps(evidence_context, ensure_ascii=False, indent=2, default=str)}

VERDICTS

1. fresh:
Use only when the supplied evidence adequately supports the claim
as valid on the evaluation date.

2. stale:
Use only when the supplied evidence establishes that the claim
was previously valid but is no longer valid on the evaluation date.
Examples include an explicitly documented end date, replacement,
termination, or a documented change that contradicts the claim.

3. unverifiable:
Use when evidence is insufficient, ambiguous, conflicting,
outdated without proof of change, or unable to establish validity
on the evaluation date.

IMPORTANT RULES

- Do not invent sources, dates, events, or evidence.
- Use only the supplied evidence IDs.
- A retrieval timestamp is not proof of when a fact was valid.
- Publication date and update date are not automatically validity dates.
- An old article does not automatically make a claim stale.
- Missing end dates do not prove that a fact remains current.
- A search result snippet may not contain enough context to establish
  the complete meaning of a claim.
- Source classifications are preliminary domain assessments.
  They do not prove that an individual page is authoritative.
- Consider whether the evidence refers to the same entity,
  relationship, location, time period, and qualifiers as the claim.
- If sources conflict and the conflict cannot be resolved from
  the supplied evidence, use unverifiable.
- Do not interpret missing evidence as proof that a claim is false.
- If the evidence does not establish historical and current validity,
  use unverifiable rather than guessing.

EVIDENCE REFERENCES

List supporting_evidence_ids only when the evidence supports
the claim at the evaluation date.

List contradicting_evidence_ids when evidence demonstrates
that the claim is no longer valid or conflicts with it.

For an unverifiable verdict, evidence references may be empty.

CONFIDENCE

Return a confidence estimate between 0 and 1.
This is a model-reported estimate, not a calibrated probability.

RATIONALE

Explain the decision using the supplied evidence.
Explain important temporal limitations or uncertainty.

OUTPUT FORMAT

Return exactly one JSON object with the following fields:

{{
    "verdict": "unverifiable",
    "rationale": "Explain the decision using the supplied evidence.",
    "temporal_interpretation": "Explain what the evidence establishes about validity on the evaluation date.",
    "supporting_evidence_ids": [],
    "contradicting_evidence_ids": [],
    "confidence": 0.5
}}

OUTPUT RULES

1. The verdict must be exactly one of:
   "fresh", "stale", or "unverifiable".
2. Both evidence ID fields must always be JSON arrays.
3. Every evidence ID must come from the supplied evidence.
4. A fresh verdict must include at least one supporting evidence ID.
5. A stale verdict must include at least one contradicting evidence ID.
6. An unverifiable verdict may have empty evidence arrays.
7. Confidence must be a number between 0 and 1, or null.
8. Do not include claim_id or evaluation_date in the response.
9. Do not omit rationale or temporal_interpretation.
10. Do not add additional fields.
11. Return a JSON object, never a bare JSON array.

Return JSON only. Do not use Markdown code fences.
Do not include explanations outside the JSON object.
"""


def verify_claim_temporally(
    claim: Claim,
    retrieval_result: EvidenceRetrievalResult,
    source_assessments: Optional[list[SourceAssessment]] = None,
    evaluation_date: Optional[date] = None,
) -> TemporalVerificationResult:
    """Verify one claim against retrieved evidence."""

    if not isinstance(claim, Claim):
        raise TemporalVerificationError(
            "A valid Claim object is required."
        )

    if not isinstance(retrieval_result, EvidenceRetrievalResult):
        raise TemporalVerificationError(
            "A valid EvidenceRetrievalResult is required."
        )

    if retrieval_result.claim_id != claim.claim_id:
        raise TemporalVerificationError(
            "Claim ID does not match the retrieval result."
        )

    if source_assessments is None:
        source_assessments = []

    if not isinstance(source_assessments, list):
        raise TemporalVerificationError(
            "Source assessments must be provided as a list."
        )

    for assessment in source_assessments:
        if not isinstance(assessment, SourceAssessment):
            raise TemporalVerificationError(
                "Every source assessment must be valid."
            )

        if assessment.claim_id != claim.claim_id:
            raise TemporalVerificationError(
                "A source assessment belongs to another claim."
            )

    evaluation_date = evaluation_date or settings.evaluation_date

    if not isinstance(evaluation_date, date):
        raise TemporalVerificationError(
            "Evaluation date must be a valid date."
        )

    model_name = settings.llm_model or "unconfigured"

    if retrieval_result.retrieval_status == "error":
        return TemporalVerificationResult(
            claim_id=claim.claim_id,
            verdict="unverifiable",
            evaluation_date=evaluation_date,
            rationale=(
                "Evidence retrieval failed. No temporal conclusion "
                "can be established."
            ),
            temporal_interpretation=(
                "The claim could not be evaluated because evidence "
                "was not successfully retrieved."
            ),
            verification_status="retrieval_error",
            model_name=model_name,
        )

    if not retrieval_result.evidence:
        return TemporalVerificationResult(
            claim_id=claim.claim_id,
            verdict="unverifiable",
            evaluation_date=evaluation_date,
            rationale="No evidence was available to verify the claim.",
            temporal_interpretation=(
                "The claim's validity on the evaluation date "
                "could not be established."
            ),
            verification_status="insufficient_evidence",
            model_name=model_name,
        )

    evidence_ids = [
        evidence.evidence_id
        for evidence in retrieval_result.evidence
    ]

    if len(evidence_ids) != len(set(evidence_ids)):
        raise TemporalVerificationError(
            "Evidence contains duplicate IDs."
        )

    for evidence in retrieval_result.evidence:
        if evidence.claim_id != claim.claim_id:
            raise TemporalVerificationError(
                "Evidence belongs to another claim."
            )

    available_evidence_ids = set(evidence_ids)

    for assessment in source_assessments:
        if assessment.evidence_id not in available_evidence_ids:
            raise TemporalVerificationError(
                "A source assessment references evidence "
                "that was not supplied."
            )

    evidence_context = _build_evidence_context(
        retrieval_result,
        source_assessments,
    )

    prompt = _build_prompt(
        claim,
        evidence_context,
        evaluation_date,
    )

    try:
        draft = generate_structured(
            prompt,
            TemporalVerificationDraft,
        )
    except (LLMResponseError, ValidationError) as exc:
        raise TemporalVerificationError(
            f"Temporal verification failed: {exc}"
        ) from exc

    _validate_evidence_references(
        draft,
        available_evidence_ids,
    )

    return TemporalVerificationResult(
        claim_id=claim.claim_id,
        verdict=draft.verdict,
        evaluation_date=evaluation_date,
        rationale=draft.rationale,
        temporal_interpretation=draft.temporal_interpretation,
        supporting_evidence_ids=draft.supporting_evidence_ids,
        contradicting_evidence_ids=draft.contradicting_evidence_ids,
        confidence=draft.confidence,
        verification_status="completed",
        model_name=model_name,
    )


def verify_claims_temporally(
    claims: list[Claim],
    retrieval_results: list[EvidenceRetrievalResult],
    source_assessments: Optional[list[SourceAssessment]] = None,
    evaluation_date: Optional[date] = None,
) -> list[TemporalVerificationResult]:
    """
    Verify multiple claims in one LLM request.

    Claims without usable evidence are handled locally.
    Claims with evidence are evaluated together, while
    maintaining independent claim and evidence references.
    """

    if not isinstance(claims, list):
        raise TemporalVerificationError(
            "Claims must be provided as a list."
        )

    if not claims:
        return []

    if any(not isinstance(claim, Claim) for claim in claims):
        raise TemporalVerificationError(
            "Every item must be a valid Claim object."
        )

    if not isinstance(retrieval_results, list):
        raise TemporalVerificationError(
            "Retrieval results must be provided as a list."
        )

    if source_assessments is None:
        source_assessments = []

    if not isinstance(source_assessments, list):
        raise TemporalVerificationError(
            "Source assessments must be provided as a list."
        )

    evaluation_date = evaluation_date or settings.evaluation_date

    if not isinstance(evaluation_date, date):
        raise TemporalVerificationError(
            "Evaluation date must be a valid date."
        )

    claim_ids = [claim.claim_id for claim in claims]

    if len(claim_ids) != len(set(claim_ids)):
        raise TemporalVerificationError(
            "Input claims contain duplicate IDs."
        )

    retrieval_by_id = {}

    for retrieval in retrieval_results:
        if not isinstance(retrieval, EvidenceRetrievalResult):
            raise TemporalVerificationError(
                "Every retrieval result must be valid."
            )

        if retrieval.claim_id in retrieval_by_id:
            raise TemporalVerificationError(
                "Duplicate retrieval results were supplied."
            )

        retrieval_by_id[retrieval.claim_id] = retrieval

    assessments_by_claim = {}

    for assessment in source_assessments:
        if not isinstance(assessment, SourceAssessment):
            raise TemporalVerificationError(
                "Every source assessment must be valid."
            )

        assessments_by_claim.setdefault(
            assessment.claim_id, []
        ).append(assessment)

    results_by_id = {}
    claims_requiring_llm = []

    model_name = settings.llm_model or "unconfigured"

    for claim in claims:

        retrieval = retrieval_by_id.get(claim.claim_id)

        if retrieval is None:
            results_by_id[claim.claim_id] = TemporalVerificationResult(
                claim_id=claim.claim_id,
                verdict="unverifiable",
                evaluation_date=evaluation_date,
                rationale=(
                    "No retrieval result was available for this claim."
                ),
                temporal_interpretation=(
                    "The claim's validity on the evaluation date "
                    "could not be established."
                ),
                verification_status="retrieval_error",
                model_name=model_name,
            )
            continue

        if retrieval.retrieval_status == "error":
            results_by_id[claim.claim_id] = TemporalVerificationResult(
                claim_id=claim.claim_id,
                verdict="unverifiable",
                evaluation_date=evaluation_date,
                rationale=(
                    "Evidence retrieval failed. No temporal "
                    "conclusion can be established."
                ),
                temporal_interpretation=(
                    "The claim could not be evaluated because evidence "
                    "was not successfully retrieved."
                ),
                verification_status="retrieval_error",
                model_name=model_name,
            )
            continue

        if not retrieval.evidence:
            results_by_id[claim.claim_id] = TemporalVerificationResult(
                claim_id=claim.claim_id,
                verdict="unverifiable",
                evaluation_date=evaluation_date,
                rationale="No evidence was available to verify the claim.",
                temporal_interpretation=(
                    "The claim's validity on the evaluation date "
                    "could not be established."
                ),
                verification_status="insufficient_evidence",
                model_name=model_name,
            )
            continue

        if any(
            evidence.claim_id != claim.claim_id
            for evidence in retrieval.evidence
        ):
            raise TemporalVerificationError(
                "Evidence belongs to another claim."
            )

        evidence_ids = [
            evidence.evidence_id
            for evidence in retrieval.evidence
        ]

        if len(evidence_ids) != len(set(evidence_ids)):
            raise TemporalVerificationError(
                "Evidence contains duplicate IDs."
            )

        for assessment in assessments_by_claim.get(
            claim.claim_id, []
        ):
            if assessment.evidence_id not in set(evidence_ids):
                raise TemporalVerificationError(
                    "A source assessment references evidence "
                    "that was not supplied."
                )

        claims_requiring_llm.append(claim)

    # One batch call for all claims with usable evidence.
    if claims_requiring_llm:

        batch_items = []
        evidence_ids_by_claim = {}

        for claim in claims_requiring_llm:

            retrieval = retrieval_by_id[claim.claim_id]

            evidence_context = _build_evidence_context(
                retrieval,
                assessments_by_claim.get(claim.claim_id, []),
            )

            evidence_ids_by_claim[claim.claim_id] = {
                evidence.evidence_id
                for evidence in retrieval.evidence
            }

            batch_items.append({
                "claim_id": claim.claim_id,
                "original_text": claim.original_span,
                "normalized_claim": _get_claim_text(claim),
                "subject": claim.subject,
                "relation": claim.relation,
                "object": claim.object,
                "claim_type": claim.claim_type,
                "qualifiers": claim.qualifiers,
                "evidence": evidence_context,
            })

        prompt = f"""
You are the temporal verification component of FreshCheck.

Evaluate every supplied claim independently against its own
evidence and the specified evaluation date.

EVALUATION DATE:
{evaluation_date.isoformat()}

CLAIMS AND THEIR EVIDENCE:
{json.dumps(batch_items, ensure_ascii=False, indent=2, default=str)}

VERDICTS:

1. fresh:
Use only when supplied evidence adequately supports the claim
as valid on the evaluation date.

2. stale:
Use only when supplied evidence establishes that the claim
was previously valid but is no longer valid on the evaluation date.

3. unverifiable:
Use when evidence is insufficient, ambiguous, conflicting,
or unable to establish validity on the evaluation date.

IMPORTANT RULES:

- Evaluate each claim independently.
- Never use evidence belonging to another claim.
- Do not invent sources, dates, events or evidence.
- Use only evidence IDs supplied for that particular claim.
- Retrieval timestamps are not proof of validity dates.
- Publication and update dates are not automatically validity dates.
- An old article does not automatically make a claim stale.
- Missing end dates do not prove a claim remains current.
- Missing evidence does not prove a claim is false.
- Conflicting evidence that cannot be resolved requires
  an unverifiable verdict.
- Source classifications are preliminary assessments.
- A fresh verdict requires supporting evidence.
- A stale verdict requires contradicting or expiry evidence.
- An unverifiable verdict may have empty evidence arrays.
- Confidence must be between 0 and 1, or null.
- Return exactly one result for every supplied claim.
- Preserve every claim_id exactly.
- Never duplicate or omit a claim.

EVIDENCE SELECTION INSTRUCTIONS:

For each claim, inspect the evidence snippets carefully.

If evidence explicitly establishes that a claimed status or
relationship ended before the evaluation date, select the
corresponding evidence ID in contradicting_evidence_ids.

For example, if a claim says an entity is currently a member
of an organisation, and supplied evidence explicitly states
that membership ended on a date before the evaluation date,
that evidence is contradicting evidence.

Do not leave contradicting_evidence_ids empty when you have
identified supplied evidence that directly establishes the
claim is no longer valid.

Do not select evidence merely because it discusses a related
topic. The evidence must actually contradict the claim.

OUTPUT FORMAT:

Return exactly one JSON object:

{{
  "results": [
    {{
      "claim_id": "C1",
      "verdict": "unverifiable",
      "rationale": "Explanation based on supplied evidence.",
      "temporal_interpretation": "Temporal interpretation.",
      "supporting_evidence_ids": [],
      "contradicting_evidence_ids": [],
      "confidence": 0.5
    }}
  ]
}}

Return JSON only. Do not include Markdown fences or
additional properties.
"""

        try:
            response = generate_structured(
                prompt,
                TemporalVerificationBatchResponse,
            )
        except Exception as exc:
            raise TemporalVerificationError(
                f"Batch temporal verification failed: {exc}"
            ) from exc

        returned_ids = [
            item.claim_id for item in response.results
        ]

        expected_ids = [
            claim.claim_id for claim in claims_requiring_llm
        ]

        if (
            len(returned_ids) != len(set(returned_ids))
            or set(returned_ids) != set(expected_ids)
        ):
            raise TemporalVerificationError(
                "Batch response contains missing, duplicate "
                "or unexpected claim IDs."
            )

        drafts_by_id = {
            item.claim_id: item
            for item in response.results
        }

        for claim_id in expected_ids:

            draft = drafts_by_id[claim_id]

            # Diagnostic logging before evidence validation.
            logger.warning(
                "Temporal verification draft | claim_id=%s "
                "| verdict=%s | supporting_ids=%s "
                "| contradicting_ids=%s | rationale=%s "
                "| temporal_interpretation=%s",
                claim_id,
                draft.verdict,
                draft.supporting_evidence_ids,
                draft.contradicting_evidence_ids,
                draft.rationale,
                draft.temporal_interpretation,
            )

            # Preserve strict evidence-reference validation.
            _validate_evidence_references(
                draft,
                evidence_ids_by_claim[claim_id],
            )

            results_by_id[claim_id] = TemporalVerificationResult(
                claim_id=claim_id,
                verdict=draft.verdict,
                evaluation_date=evaluation_date,
                rationale=draft.rationale,
                temporal_interpretation=draft.temporal_interpretation,
                supporting_evidence_ids=draft.supporting_evidence_ids,
                contradicting_evidence_ids=draft.contradicting_evidence_ids,
                confidence=draft.confidence,
                verification_status="completed",
                model_name=model_name,
            )

    # Restore original claim order.
    return [
        results_by_id[claim.claim_id]
        for claim in claims
    ]
