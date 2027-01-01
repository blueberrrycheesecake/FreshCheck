
import pytest
from pydantic import BaseModel

from app.services.llm_client import (
    extract_json,
    LLMResponseError,
)


class ExampleResponse(BaseModel):
    answer: str
    count: int


def test_extract_valid_json():
    result = extract_json(
        '{"answer": "Fresh", "count": 2}'
    )

    assert result["answer"] == "Fresh"
    assert result["count"] == 2


def test_extract_json_with_code_fence():
    result = extract_json(
        '```json\n{"answer": "Fresh", "count": 2}\n```'
    )

    assert result["answer"] == "Fresh"


def test_reject_invalid_json():
    with pytest.raises(LLMResponseError):
        extract_json('This is not JSON')


def test_reject_empty_response():
    with pytest.raises(LLMResponseError):
        extract_json("")


def test_reject_json_array():
    with pytest.raises(LLMResponseError):
        extract_json('[{"answer": "Fresh"}]')


def test_validate_response_schema():
    parsed = extract_json(
        '{"answer": "Fresh", "count": 2}'
    )

    result = ExampleResponse.model_validate(parsed)

    assert result.answer == "Fresh"
    assert result.count == 2
