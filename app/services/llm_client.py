
import json
import re
from typing import TypeVar, Type

from openai import (
    OpenAI,
    APIError,
    APIConnectionError,
    APITimeoutError,
    RateLimitError,
)

from pydantic import BaseModel, ValidationError

from app.config import settings


T = TypeVar("T", bound=BaseModel)


class LLMResponseError(Exception):
    """Raised when the model returns an unusable response."""


def create_client() -> OpenAI:
    settings.validate_llm_settings()

    client_options = {
        "api_key": settings.llm_api_key,
        "timeout": 30.0,
        "max_retries": 2,
    }

    if settings.llm_base_url:
        client_options["base_url"] = settings.llm_base_url

    return OpenAI(**client_options)


def extract_json(text: str) -> dict:
    """Parse a JSON object from the model's response."""

    if not text or not text.strip():
        raise LLMResponseError(
            "The model returned an empty response."
        )

    cleaned = text.strip()

    cleaned = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    try:
        result = json.loads(cleaned)

    except json.JSONDecodeError as exc:
        raise LLMResponseError(
            "The model did not return valid JSON."
        ) from exc

    if not isinstance(result, dict):
        raise LLMResponseError(
            "Expected a JSON object as the response."
        )

    return result


def generate_structured(
    prompt: str,
    response_model: Type[T],
) -> T:
    """Generate and validate structured model output."""

    try:
        client = create_client()

        response = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Follow the user's instructions carefully. "
                        "Return only one valid JSON object. "
                        "Do not invent sources or evidence. "
                        "If information is uncertain, represent "
                        "that uncertainty explicitly."
                    ),
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            temperature=0,
        )

    except RateLimitError as exc:
        raise LLMResponseError(
            "The model provider rate limit was reached. "
            "Try again later."
        ) from exc

    except APITimeoutError as exc:
        raise LLMResponseError(
            "The model request timed out."
        ) from exc

    except APIConnectionError as exc:
        raise LLMResponseError(
            "Could not connect to the model provider."
        ) from exc

    except APIError as exc:
        raise LLMResponseError(
            "The model provider returned an API error."
        ) from exc

    except (ValueError, TypeError) as exc:
        raise LLMResponseError(
            "The model client configuration is invalid."
        ) from exc

    if not response.choices:
        raise LLMResponseError(
            "The provider returned no response choices."
        )

    content = response.choices[0].message.content

    parsed = extract_json(content)

    try:
        return response_model.model_validate(parsed)

    except ValidationError as exc:
        raise LLMResponseError(
            "The model response did not match the expected schema."
        ) from exc
