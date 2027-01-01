
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


VerificationVerdict = Literal[
    "fresh",
    "stale",
    "unverifiable",
]


class TemporalVerificationDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: VerificationVerdict

    rationale: str = Field(min_length=1)

    temporal_interpretation: str = Field(min_length=1)

    supporting_evidence_ids: list[str] = Field(
        default_factory=list
    )

    contradicting_evidence_ids: list[str] = Field(
        default_factory=list
    )

    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )


class TemporalVerificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str

    verdict: VerificationVerdict

    evaluation_date: date

    rationale: str = Field(min_length=1)

    temporal_interpretation: str = Field(min_length=1)

    supporting_evidence_ids: list[str] = Field(
        default_factory=list
    )

    contradicting_evidence_ids: list[str] = Field(
        default_factory=list
    )

    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    verification_status: Literal[
        "completed",
        "insufficient_evidence",
        "retrieval_error",
    ] = "completed"

    model_name: str


class TemporalVerificationBatchItemDraft(
    TemporalVerificationDraft
):
    """One claim's decision inside a batch response."""

    claim_id: str


class TemporalVerificationBatchResponse(BaseModel):
    """Structured response containing decisions for multiple claims."""

    model_config = ConfigDict(extra="forbid")

    results: list[TemporalVerificationBatchItemDraft]
