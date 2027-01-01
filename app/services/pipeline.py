
import logging
from datetime import date
from time import perf_counter
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.config import settings

from app.schemas.claims import Claim
from app.schemas.volatility import VolatilityResult
from app.schemas.evidence import EvidenceRetrievalResult
from app.schemas.verification import TemporalVerificationResult

from app.services.extract import extract_claims
from app.services.normalize import normalize_claims
from app.services.volatility import classify_volatility
from app.services.retrieve import retrieve_claim_evidence
from app.services.tavily_search import tavily_search
from app.services.source_quality import (
    SourceAssessment,
    assess_retrieval_results,
)
from app.services.temporal_verify import verify_claims_temporally
from app.services.explanations import (
    ClaimExplanation,
    explain_temporal_verification,
)
from app.services.aggregation import (
    DocumentAggregationResult,
    aggregate_document_results,
)


logger = logging.getLogger("freshcheck.pipeline")


class PipelineError(Exception):
    """Raised when a required pipeline stage fails."""

    def __init__(self, stage: str, message: str):
        self.stage = stage
        self.message = message
        super().__init__(f"{stage}: {message}")


class FreshCheckAnalysisResult(BaseModel):
    """Complete structured output of a FreshCheck analysis."""

    model_config = ConfigDict(extra="forbid")

    evaluation_date: date

    claims: list[Claim] = Field(default_factory=list)

    volatility_results: list[VolatilityResult] = Field(
        default_factory=list
    )

    retrieval_results: list[EvidenceRetrievalResult] = Field(
        default_factory=list
    )

    source_assessments: list[SourceAssessment] = Field(
        default_factory=list
    )

    verification_results: list[TemporalVerificationResult] = Field(
        default_factory=list
    )

    explanations: list[ClaimExplanation] = Field(
        default_factory=list
    )

    document_summary: DocumentAggregationResult


def analyze_text(
    text: str,
    evaluation_date: Optional[date] = None,
    max_results: int = 5,
) -> FreshCheckAnalysisResult:
    """
    Execute the complete FreshCheck analysis pipeline.

    Pipeline stages:
    1. Claim extraction
    2. Claim normalization
    3. Volatility classification
    4. Evidence retrieval
    5. Source-quality assessment
    6. Batch temporal verification
    7. Explanation generation
    8. Document-level aggregation

    Retrieval failures are handled at claim level.
    Failures in required processing stages stop the analysis.
    """

    # --------------------------------------------------
    # Input validation
    # --------------------------------------------------

    if not isinstance(text, str) or not text.strip():
        raise PipelineError(
            "input_validation",
            "Input text must be a non-empty string.",
        )

    if evaluation_date is None:
        evaluation_date = settings.evaluation_date

    if not isinstance(evaluation_date, date):
        raise PipelineError(
            "input_validation",
            "Evaluation date must be a valid date.",
        )

    if (
        not isinstance(max_results, int)
        or isinstance(max_results, bool)
        or not 1 <= max_results <= 20
    ):
        raise PipelineError(
            "input_validation",
            "max_results must be between 1 and 20.",
        )

    pipeline_start = perf_counter()
    stage_timings = {}

    logger.info(
        "FreshCheck pipeline started | evaluation_date=%s | input_characters=%d",
        evaluation_date,
        len(text),
    )

    # --------------------------------------------------
    # Stage 1: Claim extraction
    # --------------------------------------------------

    logger.info("Stage started: claim_extraction")
    stage_start = perf_counter()

    try:
        extraction_result = extract_claims(text)

    except Exception as exc:
        logger.exception("Stage failed: claim_extraction")
        raise PipelineError(
            "claim_extraction",
            str(exc),
        ) from exc

    stage_timings["claim_extraction"] = round(
        perf_counter() - stage_start, 4
    )

    claims = extraction_result.claims

    logger.info(
        "Stage completed: claim_extraction | duration=%.2fs | claims=%d",
        stage_timings["claim_extraction"],
        len(claims),
    )

    # Handle documents containing no extractable claims.
    if not claims:
        empty_summary = aggregate_document_results([])

        stage_timings["total_pipeline"] = round(
            perf_counter() - pipeline_start, 4
        )

        logger.info(
            "FreshCheck pipeline completed | no claims extracted | total_duration=%.2fs | timings=%s",
            stage_timings["total_pipeline"],
            stage_timings,
        )

        return FreshCheckAnalysisResult(
            evaluation_date=evaluation_date,
            claims=[],
            volatility_results=[],
            retrieval_results=[],
            source_assessments=[],
            verification_results=[],
            explanations=[],
            document_summary=empty_summary,
        )

    # --------------------------------------------------
    # Stage 2: Claim normalization
    # --------------------------------------------------

    logger.info("Stage started: claim_normalization")
    stage_start = perf_counter()

    try:
        normalization_result = normalize_claims(
            claims,
            context=text,
        )

        claims = normalization_result.claims

    except Exception as exc:
        logger.exception("Stage failed: claim_normalization")
        raise PipelineError(
            "claim_normalization",
            str(exc),
        ) from exc

    stage_timings["claim_normalization"] = round(
        perf_counter() - stage_start, 4
    )

    logger.info(
        "Stage completed: claim_normalization | duration=%.2fs | claims=%d",
        stage_timings["claim_normalization"],
        len(claims),
    )

    # --------------------------------------------------
    # Stage 3: Volatility classification
    # --------------------------------------------------

    logger.info("Stage started: volatility_classification")
    stage_start = perf_counter()

    try:
        volatility_results = classify_volatility(claims)

    except Exception as exc:
        logger.exception("Stage failed: volatility_classification")
        raise PipelineError(
            "volatility_classification",
            str(exc),
        ) from exc

    stage_timings["volatility_classification"] = round(
        perf_counter() - stage_start, 4
    )

    logger.info(
        "Stage completed: volatility_classification | duration=%.2fs",
        stage_timings["volatility_classification"],
    )

    # --------------------------------------------------
    # Stage 4: Evidence retrieval
    # --------------------------------------------------

    logger.info(
        "Stage started: evidence_retrieval | claims=%d",
        len(claims),
    )
    stage_start = perf_counter()

    try:
        retrieval_results = retrieve_claim_evidence(
            claims=claims,
            search_function=tavily_search,
            max_results=max_results,
        )

    except Exception as exc:
        logger.exception("Stage failed: evidence_retrieval")
        raise PipelineError(
            "evidence_retrieval",
            str(exc),
        ) from exc

    retrieval_by_claim = {
        result.claim_id: result
        for result in retrieval_results
    }

    # Ensure every claim has a corresponding retrieval result.
    for claim in claims:
        if claim.claim_id not in retrieval_by_claim:
            retrieval_by_claim[claim.claim_id] = (
                EvidenceRetrievalResult(
                    claim_id=claim.claim_id,
                    query=(
                        claim.normalized_claim
                        or claim.original_span
                    ),
                    evidence=[],
                    retrieval_status="error",
                    error_message=(
                        "Retrieval service returned no result "
                        "for this claim."
                    ),
                )
            )

    # Preserve the original claim order.
    retrieval_results = [
        retrieval_by_claim[claim.claim_id]
        for claim in claims
    ]

    stage_timings["evidence_retrieval"] = round(
        perf_counter() - stage_start, 4
    )

    total_evidence = sum(
        len(item.evidence)
        for item in retrieval_results
    )

    logger.info(
        "Stage completed: evidence_retrieval | duration=%.2fs | claims=%d | evidence=%d",
        stage_timings["evidence_retrieval"],
        len(claims),
        total_evidence,
    )

    # --------------------------------------------------
    # Stage 5: Source-quality assessment
    # --------------------------------------------------

    logger.info("Stage started: source_quality_assessment")
    stage_start = perf_counter()

    try:
        source_assessments = assess_retrieval_results(
            retrieval_results
        )

    except Exception as exc:
        logger.exception("Stage failed: source_quality_assessment")
        raise PipelineError(
            "source_quality_assessment",
            str(exc),
        ) from exc

    assessments_by_claim: dict[
        str, list[SourceAssessment]
    ] = {}

    for assessment in source_assessments:
        assessments_by_claim.setdefault(
            assessment.claim_id,
            [],
        ).append(assessment)

    stage_timings["source_quality_assessment"] = round(
        perf_counter() - stage_start, 4
    )

    logger.info(
        "Stage completed: source_quality_assessment | duration=%.2fs | assessments=%d",
        stage_timings["source_quality_assessment"],
        len(source_assessments),
    )

    # --------------------------------------------------
    # Stage 6: Batch temporal verification
    # --------------------------------------------------

    logger.info(
        "Stage started: temporal_verification | claims=%d",
        len(claims),
    )
    stage_start = perf_counter()

    try:
        verification_results = verify_claims_temporally(
            claims=claims,
            retrieval_results=retrieval_results,
            source_assessments=source_assessments,
            evaluation_date=evaluation_date,
        )

    except Exception as exc:
        logger.exception(
            "Stage failed: temporal_verification"
        )
        raise PipelineError(
            "temporal_verification",
            str(exc),
        ) from exc

    stage_timings["temporal_verification"] = round(
        perf_counter() - stage_start, 4
    )

    logger.info(
        "Stage completed: temporal_verification | duration=%.2fs | claims=%d",
        stage_timings["temporal_verification"],
        len(verification_results),
    )

    # --------------------------------------------------
    # Stage 7: Explanation generation
    # --------------------------------------------------

    logger.info(
        "Stage started: explanation_generation | claims=%d",
        len(claims),
    )
    stage_start = perf_counter()

    explanations = []

    for claim, verification in zip(
        claims,
        verification_results,
    ):
        retrieval_result = retrieval_by_claim[claim.claim_id]

        try:
            explanation = explain_temporal_verification(
                claim=claim,
                verification=verification,
                retrieval_result=retrieval_result,
                source_assessments=assessments_by_claim.get(
                    claim.claim_id,
                    [],
                ),
            )

        except Exception as exc:
            logger.exception(
                "Explanation generation failed | claim_id=%s",
                claim.claim_id,
            )
            raise PipelineError(
                f"explanation_generation_{claim.claim_id}",
                str(exc),
            ) from exc

        explanations.append(explanation)

    stage_timings["explanation_generation"] = round(
        perf_counter() - stage_start, 4
    )

    logger.info(
        "Stage completed: explanation_generation | duration=%.2fs | explanations=%d",
        stage_timings["explanation_generation"],
        len(explanations),
    )

    # --------------------------------------------------
    # Stage 8: Document-level aggregation
    # --------------------------------------------------

    logger.info("Stage started: document_aggregation")
    stage_start = perf_counter()

    try:
        document_summary = aggregate_document_results(
            verification_results
        )

    except Exception as exc:
        logger.exception("Stage failed: document_aggregation")
        raise PipelineError(
            "document_aggregation",
            str(exc),
        ) from exc

    stage_timings["document_aggregation"] = round(
        perf_counter() - stage_start, 4
    )

    logger.info(
        "Stage completed: document_aggregation | duration=%.2fs",
        stage_timings["document_aggregation"],
    )

    # --------------------------------------------------
    # Total pipeline execution time
    # --------------------------------------------------

    stage_timings["total_pipeline"] = round(
        perf_counter() - pipeline_start, 4
    )

    logger.info(
        "FreshCheck pipeline completed | total_duration=%.2fs | timings=%s",
        stage_timings["total_pipeline"],
        stage_timings,
    )

    # --------------------------------------------------
    # Final result
    # --------------------------------------------------

    return FreshCheckAnalysisResult(
        evaluation_date=evaluation_date,
        claims=claims,
        volatility_results=volatility_results,
        retrieval_results=retrieval_results,
        source_assessments=source_assessments,
        verification_results=verification_results,
        explanations=explanations,
        document_summary=document_summary,
    )
