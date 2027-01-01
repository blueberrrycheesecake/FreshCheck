
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


VolatilityLabel = Literal["static", "slow", "fast"]


class VolatilityDraft(BaseModel):
    """Volatility classification proposed by the LLM."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str

    volatility: VolatilityLabel

    rationale: str = Field(min_length=1)

    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Model-reported confidence; not calibrated."
    )


class VolatilityResponse(BaseModel):
    """Structured response containing classifications."""

    model_config = ConfigDict(extra="forbid")

    classifications: list[VolatilityDraft]


class VolatilityResult(BaseModel):
    """Validated volatility result stored by FreshCheck."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    volatility: VolatilityLabel
    rationale: str
    confidence: float | None = None
    model_name: str
