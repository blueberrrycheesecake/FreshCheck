
import pytest

from app.services import tavily_search as tavily_module
from app.services.tavily_search import (
    tavily_search,
    TavilySearchError,
    clear_search_cache,
)


@pytest.fixture(autouse=True)
def reset_search_cache():
    clear_search_cache()
    yield
    clear_search_cache()


def test_tavily_search_converts_results(monkeypatch):

    monkeypatch.setattr(
        tavily_module.settings,
        "tavily_api_key",
        "test-key",
    )

    class FakeTavilyClient:

        def __init__(self, api_key):
            self.api_key = api_key

        def search(self, query, **kwargs):
            return {
                "results": [
                    {
                        "url": "https://example.com/article",
                        "title": "Example article",
                        "content": "Example evidence snippet.",
                        "published_date": "2025-05-10",
                    }
                ]
            }

    monkeypatch.setattr(
        tavily_module,
        "TavilyClient",
        FakeTavilyClient,
    )

    results = tavily_search("Example search query")

    assert len(results) == 1
    assert str(results[0].source_url) == (
        "https://example.com/article"
    )
    assert results[0].source_title == "Example article"
    assert results[0].snippet == "Example evidence snippet."


def test_tavily_search_uses_basic_depth(monkeypatch):

    captured = {}

    class RecordingClient:

        def __init__(self, api_key):
            captured["api_key"] = api_key

        def search(self, query, **kwargs):
            captured["query"] = query
            captured["options"] = kwargs

            return {"results": []}

    monkeypatch.setattr(
        tavily_module.settings,
        "tavily_api_key",
        "test-key",
    )

    monkeypatch.setattr(
        tavily_module,
        "TavilyClient",
        RecordingClient,
    )

    tavily_search("Example query", max_results=3)

    assert captured["query"] == "Example query"
    assert captured["options"]["search_depth"] == "basic"
    assert captured["options"]["max_results"] == 3
    assert captured["options"]["include_answer"] is False
    assert captured["options"]["include_raw_content"] is False


def test_missing_api_key_is_rejected(monkeypatch):

    monkeypatch.setattr(
        tavily_module.settings,
        "tavily_api_key",
        "",
    )

    with pytest.raises(TavilySearchError):
        tavily_search("Example query")


def test_empty_query_is_rejected():

    with pytest.raises(TavilySearchError):
        tavily_search("   ")


def test_invalid_result_count_is_rejected():

    with pytest.raises(TavilySearchError):
        tavily_search("Example query", max_results=0)


def test_unusable_publication_date_becomes_none(monkeypatch):

    monkeypatch.setattr(
        tavily_module.settings,
        "tavily_api_key",
        "test-key",
    )

    class InvalidDateClient:

        def __init__(self, api_key):
            pass

        def search(self, query, **kwargs):
            return {
                "results": [
                    {
                        "url": "https://example.com/article",
                        "title": "Example",
                        "content": "Example snippet",
                        "published_date": "not-a-date",
                    }
                ]
            }

    monkeypatch.setattr(
        tavily_module,
        "TavilyClient",
        InvalidDateClient,
    )

    results = tavily_search("Example query")

    assert len(results) == 1
    assert results[0].published_at is None


def test_missing_url_result_is_skipped(monkeypatch):

    monkeypatch.setattr(
        tavily_module.settings,
        "tavily_api_key",
        "test-key",
    )

    class IncompleteClient:

        def __init__(self, api_key):
            pass

        def search(self, query, **kwargs):
            return {
                "results": [
                    {
                        "title": "Missing URL",
                        "content": "This result has no URL.",
                    }
                ]
            }

    monkeypatch.setattr(
        tavily_module,
        "TavilyClient",
        IncompleteClient,
    )

    results = tavily_search(
        "A unique query for missing URL test",
        max_results=7,
    )

    assert results == []



def test_identical_search_uses_cache(monkeypatch):

    monkeypatch.setattr(
        tavily_module.settings,
        "tavily_api_key",
        "test-key",
    )

    calls = {"count": 0}

    class CountingClient:

        def __init__(self, api_key):
            pass

        def search(self, query, **kwargs):
            calls["count"] += 1

            return {
                "results": [
                    {
                        "url": "https://example.com/cached",
                        "title": "Cached result",
                        "content": "Cached evidence.",
                    }
                ]
            }

    monkeypatch.setattr(
        tavily_module,
        "TavilyClient",
        CountingClient,
    )

    first = tavily_search("Example cache query")
    second = tavily_search("Example cache query")

    assert calls["count"] == 1
    assert len(first) == 1
    assert len(second) == 1

    # Cached results should preserve their original retrieval timestamp.
    assert first[0].retrieved_at == second[0].retrieved_at

    # Returned objects should be independent copies.
    assert first[0] is not second[0]


def test_expired_cache_triggers_new_search(monkeypatch):

    monkeypatch.setattr(
        tavily_module.settings,
        "tavily_api_key",
        "test-key",
    )

    clock = {"now": 100.0}
    calls = {"count": 0}

    monkeypatch.setattr(
        tavily_module,
        "monotonic",
        lambda: clock["now"],
    )

    class CountingClient:

        def __init__(self, api_key):
            pass

        def search(self, query, **kwargs):
            calls["count"] += 1

            return {
                "results": [
                    {
                        "url": "https://example.com/expiry",
                        "title": "Expiry result",
                        "content": "Evidence snippet.",
                    }
                ]
            }

    monkeypatch.setattr(
        tavily_module,
        "TavilyClient",
        CountingClient,
    )

    first = tavily_search("Cache expiry query")

    # Still within the five-minute cache period.
    clock["now"] = 200.0
    second = tavily_search("Cache expiry query")

    assert calls["count"] == 1
    assert first[0].retrieved_at == second[0].retrieved_at

    # Move beyond the five-minute expiry.
    clock["now"] = 401.0
    third = tavily_search("Cache expiry query")

    assert calls["count"] == 2
    assert third[0].retrieved_at >= first[0].retrieved_at


def test_different_result_limits_use_separate_cache_entries(monkeypatch):

    monkeypatch.setattr(
        tavily_module.settings,
        "tavily_api_key",
        "test-key",
    )

    calls = {"count": 0}

    class CountingClient:

        def __init__(self, api_key):
            pass

        def search(self, query, **kwargs):
            calls["count"] += 1

            return {"results": []}

    monkeypatch.setattr(
        tavily_module,
        "TavilyClient",
        CountingClient,
    )

    tavily_search("Cache limit query", max_results=3)
    tavily_search("Cache limit query", max_results=5)

    assert calls["count"] == 2
