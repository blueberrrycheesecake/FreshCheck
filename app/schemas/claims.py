
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class ClaimDraft(BaseModel):
    """A factual claim extracted by the language model."""

    model_config = ConfigDict(extra="forbid")

    original_span: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    relation: str = Field(min_length=1)
    object: str = Field(min_length=1)
    claim_type: str = Field(min_length=1)

    qualifiers: list[str] = Field(default_factory=list)

    extraction_confidence: Optional[float] = Field(
        default=None,
        ge=0,
        le=1
    )


class ClaimExtractionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claims: list[ClaimDraft]


class Claim(BaseModel):
    """A validated claim stored internally by FreshCheck."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    original_span: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)

    normalized_claim: Optional[str] = None

    subject: str
    relation: str
    object: str
    claim_type: str

    qualifiers: list[str] = Field(default_factory=list)

    extraction_confidence: Optional[float] = Field(
        default=None,
        ge=0,
        le=1
    )

    normalization_uncertain: bool = False
    normalization_note: Optional[str] = None


class ClaimExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claims: list[Claim]


class NormalizedClaimDraft(BaseModel):
    """Normalization response for one extracted claim."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    normalized_claim: str = Field(min_length=1)

    subject: str = Field(min_length=1)
    relation: str = Field(min_length=1)
    object: str = Field(min_length=1)

    qualifiers: list[str] = Field(default_factory=list)

    normalization_uncertain: bool = False
    normalization_note: Optional[str] = None


class ClaimNormalizationResponse(BaseModel):
    """Structured response expected from the normalization model."""

    model_config = ConfigDict(extra="forbid")

    claims: list[NormalizedClaimDraft]
