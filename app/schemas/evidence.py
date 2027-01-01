
from datetime import datetime, timezone
from typing import Optional, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


SourceType = Literal[
    "official",
    "government",
    "academic",
    "news",
    "reference",
    "other",
    "unknown",
]


class SearchResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_url: HttpUrl
    source_title: str = Field(min_length=1)
    snippet: str = ""

    published_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    # Actual time the search provider retrieved this result.
    retrieved_at: Optional[datetime] = None

    source_type: Optional[SourceType] = "unknown"
    rank: Optional[int] = Field(default=None, ge=1)


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    claim_id: str

    source_url: HttpUrl
    source_title: str = Field(min_length=1)
    snippet: str = ""

    publisher_domain: Optional[str] = None

    published_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    retrieved_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    source_type: Optional[SourceType] = "unknown"
    rank: Optional[int] = Field(default=None, ge=1)


class EvidenceRetrievalResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str
    query: str

    evidence: list[EvidenceRecord] = Field(default_factory=list)

    retrieval_status: Literal[
        "success",
        "no_results",
        "error",
    ] = "success"

    error_message: Optional[str] = None
