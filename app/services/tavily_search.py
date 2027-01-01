
from datetime import date, datetime, time, timezone
from time import monotonic
from typing import Any
import logging

from tavily.tavily import (
    TavilyClient,
    BadRequestError,
    ForbiddenError,
    InvalidAPIKeyError,
    KeylessUnsupportedEndpointError,
    MissingAPIKeyError,
    TavilyKeylessLimitError,
    TimeoutError as TavilyTimeoutError,
    UsageLimitExceededError,
)

from app.config import settings
from app.schemas.evidence import SearchResult


logger = logging.getLogger(__name__)


class TavilySearchError(Exception):
    """Raised when the Tavily search provider cannot be used."""


CACHE_TTL_SECONDS = 300
REQUEST_TIMEOUT_SECONDS = 30

_SEARCH_CACHE: dict[
    tuple[str, int],
    tuple[float, list[SearchResult]],
] = {}


def clear_search_cache() -> None:
    """Clear cached search results. Useful for tests."""
    _SEARCH_CACHE.clear()


def _parse_published_date(value: Any) -> datetime | None:
    """Convert a provider date into a timezone-aware datetime."""

    if not value:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    if isinstance(value, date):
        return datetime.combine(
            value,
            time.min,
            tzinfo=timezone.utc,
        )

    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except ValueError:
            try:
                parsed_date = date.fromisoformat(value)
                return datetime.combine(
                    parsed_date,
                    time.min,
                    tzinfo=timezone.utc,
                )
            except ValueError:
                return None

    return None


def tavily_search(
    query: str,
    max_results: int = 5,
) -> list[SearchResult]:
    """Search Tavily and convert results into FreshCheck's schema."""

    if not isinstance(query, str) or not query.strip():
        raise TavilySearchError(
            "Search query must be a non-empty string."
        )

    if (
        not isinstance(max_results, int)
        or isinstance(max_results, bool)
        or not 1 <= max_results <= 20
    ):
        raise TavilySearchError(
            "max_results must be between 1 and 20."
        )

    normalized_query = " ".join(query.split()).casefold()
    cache_key = (normalized_query, max_results)

    cached = _SEARCH_CACHE.get(cache_key)

    if cached is not None:
        expiry, cached_results = cached

        if monotonic() < expiry:
            return [
                result.model_copy(deep=True)
                for result in cached_results
            ]

        _SEARCH_CACHE.pop(cache_key, None)

    api_key = settings.tavily_api_key

    if not api_key:
        raise TavilySearchError(
            "TAVILY_API_KEY is missing. "
            "Configure it in the .env file."
        )

    try:
        client = TavilyClient(api_key=api_key)

        response = client.search(
            query=query.strip(),
            search_depth="basic",
            topic="general",
            max_results=max_results,
            include_answer=False,
            include_raw_content=False,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )

    except InvalidAPIKeyError as exc:
        raise TavilySearchError(
            "Tavily API key is invalid."
        ) from exc

    except MissingAPIKeyError as exc:
        raise TavilySearchError(
            "Tavily API key is missing."
        ) from exc

    except UsageLimitExceededError as exc:
        raise TavilySearchError(
            "Tavily usage limit has been exceeded."
        ) from exc

    except TavilyKeylessLimitError as exc:
        raise TavilySearchError(
            "Tavily keyless usage limit has been exceeded."
        ) from exc

    except ForbiddenError as exc:
        raise TavilySearchError(
            "Tavily denied the search request."
        ) from exc

    except BadRequestError as exc:
        raise TavilySearchError(
            "Tavily rejected the search request."
        ) from exc

    except KeylessUnsupportedEndpointError as exc:
        raise TavilySearchError(
            "The requested Tavily endpoint requires authentication."
        ) from exc

    except TavilyTimeoutError as exc:
        raise TavilySearchError(
            "Tavily search request timed out."
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected Tavily search failure.")
        raise TavilySearchError(
            "An unexpected Tavily search failure occurred."
        ) from exc

    if not isinstance(response, dict):
        raise TavilySearchError(
            "Tavily returned an unexpected response format."
        )

    raw_results = response.get("results", [])

    if not isinstance(raw_results, list):
        raise TavilySearchError(
            "Tavily results field is not a list."
        )

    retrieved_at = datetime.now(timezone.utc)
    converted_results = []
    invalid_results = 0

    for position, item in enumerate(raw_results, start=1):

        if not isinstance(item, dict):
            invalid_results += 1
            continue

        url = item.get("url")
        title = item.get("title")

        if not url or not title:
            invalid_results += 1
            continue

        try:
            result = SearchResult(
                source_url=url,
                source_title=str(title),
                snippet=str(item.get("content") or ""),
                published_at=_parse_published_date(
                    item.get("published_date")
                ),
                updated_at=None,
                retrieved_at=retrieved_at,
                source_type="unknown",
                rank=position,
            )

        except Exception:
            invalid_results += 1
            continue

        converted_results.append(result)

    if invalid_results:
        logger.warning(
            "Tavily returned %d invalid search result(s).",
            invalid_results,
        )

    _SEARCH_CACHE[cache_key] = (
        monotonic() + CACHE_TTL_SECONDS,
        [
            result.model_copy(deep=True)
            for result in converted_results
        ],
    )

    return converted_results
