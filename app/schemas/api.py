
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(
        min_length=20,
        max_length=10000,
        description="Text submitted for freshness analysis.",
    )

    evaluation_date: date | None = None


class HealthResponse(BaseModel):
    status: str
    application: str


class AnalyzeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    status: str
    message: str
    result: dict[str, Any]
