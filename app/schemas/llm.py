
from pydantic import BaseModel, ConfigDict


class LLMResult(BaseModel):
    """Validated result returned by an LLM operation."""

    model_config = ConfigDict(extra="forbid")

    data: dict
