
from datetime import datetime

import pytest

from app.schemas.claims import Claim
from app.schemas.evidence import SearchResult
from app.services.retrieve import (
    build_search_query,
    retrieve_claim_evidence,
    EvidenceRetrievalError,
    _normalize_url_for_deduplication,
)


def make_claim(
    claim_id="C1",
    original_span="Google released Gemini.",
    normalized_claim="Google released Gemini.",
    uncertain=False,
):
    return Claim(
        claim_id=claim_id,
        original_span=original_span,
        start_char=0,
        end_char=len(original_span),
        normalized_claim=normalized_claim,
        subject="Google",
        relation="released",
        object="Gemini",
        claim_type="product_release",
        qualifiers=[],
        normalization_uncertain=uncertain,
    )


def make_search_result(
    url="https://example.com/article",
    title="Example article",
    snippet="Google released Gemini.",
    rank=None,
):
    return SearchResult(
        source_url=url,
        source_title=title,
        snippet=snippet,
        source_type="news",
        rank=rank,
    )


def test_build_search_query_uses_normalized_claim():

    claim = make_claim(
        normalized_claim="Google released Gemini in 2023."
    )

    assert build_search_query(claim) == (
        "Google released Gemini in 2023."
    )


def test_uncertain_normalization_uses_original_span():

    claim = make_claim(
        original_span="It was released in 2023.",
        normalized_claim="Company X released it.",
        uncertain=True,
    )

    assert build_search_query(claim) == (
        "It was released in 2023."
    )


def test_retrieves_evidence_for_claim():

    claim = make_claim()

    def fake_search(query, max_results):
        return [make_search_result()]

    results = retrieve_claim_evidence([claim], fake_search)

    assert len(results) == 1
    assert results[0].claim_id == "C1"
    assert results[0].retrieval_status == "success"
    assert len(results[0].evidence) == 1


def test_evidence_is_linked_to_correct_claim():

    claim = make_claim()

    def fake_search(query, max_results):
        return [make_search_result()]

    results = retrieve_claim_evidence([claim], fake_search)

    assert results[0].evidence[0].claim_id == "C1"


def test_duplicate_urls_are_removed():

    claim = make_claim()

    def fake_search(query, max_results):
        return [
            make_search_result(),
            make_search_result(),
        ]

    results = retrieve_claim_evidence([claim], fake_search)

    assert len(results[0].evidence) == 1


def test_no_results_are_recorded_correctly():

    claim = make_claim()

    results = retrieve_claim_evidence(
        [claim],
        lambda query, limit: [],
    )

    assert results[0].retrieval_status == "no_results"
    assert results[0].evidence == []


def test_search_failure_does_not_crash_pipeline():

    claim = make_claim()

    def fake_search(query, max_results):
        raise RuntimeError("Provider unavailable")

    results = retrieve_claim_evidence([claim], fake_search)

    assert results[0].retrieval_status == "error"
    assert "Provider unavailable" in results[0].error_message


def test_multiple_claims_are_processed():

    first = make_claim("C1")

    second = make_claim(
        claim_id="C2",
        original_span="Microsoft released Copilot.",
    )

    def fake_search(query, max_results):
        return [
            make_search_result(
                url=f"https://example.com/{query.split()[0]}"
            )
        ]

    results = retrieve_claim_evidence(
        [first, second],
        fake_search,
    )

    assert len(results) == 2
    assert results[0].claim_id == "C1"
    assert results[1].claim_id == "C2"


def test_retrieval_timestamp_is_recorded():

    claim = make_claim()

    results = retrieve_claim_evidence(
        [claim],
        lambda query, limit: [make_search_result()],
    )

    timestamp = results[0].evidence[0].retrieved_at

    assert isinstance(timestamp, datetime)
    assert timestamp.tzinfo is not None


def test_invalid_max_results_is_rejected():

    claim = make_claim()

    with pytest.raises(EvidenceRetrievalError):
        retrieve_claim_evidence(
            [claim],
            lambda query, limit: [],
            max_results=0,
        )


def test_invalid_search_function_is_rejected():

    claim = make_claim()

    with pytest.raises(EvidenceRetrievalError):
        retrieve_claim_evidence([claim], None)


def test_empty_claim_list_returns_empty_results():

    results = retrieve_claim_evidence(
        [],
        lambda query, limit: [],
    )

    assert results == []


def test_duplicate_input_claim_ids_are_rejected():

    first = make_claim("C1")
    second = make_claim("C1")

    with pytest.raises(EvidenceRetrievalError):
        retrieve_claim_evidence(
            [first, second],
            lambda query, limit: [],
        )


# --------------------------------------------------
# URL NORMALIZATION TESTS
# --------------------------------------------------

def test_url_normalization_removes_utm_parameters():

    url = (
        "https://example.com/article"
        "?utm_source=google&utm_campaign=test"
    )

    normalized = _normalize_url_for_deduplication(url)

    assert normalized == "https://example.com/article"


def test_url_normalization_removes_tracking_parameters():

    url = (
        "https://example.com/article"
        "?gclid=123&fbclid=456"
    )

    normalized = _normalize_url_for_deduplication(url)

    assert normalized == "https://example.com/article"


def test_url_normalization_removes_fragment():

    url = "https://example.com/article#section-two"

    normalized = _normalize_url_for_deduplication(url)

    assert normalized == "https://example.com/article"


def test_url_normalization_removes_www_prefix():

    url = "https://www.example.com/article"

    normalized = _normalize_url_for_deduplication(url)

    assert normalized == "https://example.com/article"


def test_url_normalization_lowercases_hostname():

    url = "https://EXAMPLE.COM/article"

    normalized = _normalize_url_for_deduplication(url)

    assert normalized == "https://example.com/article"


def test_url_normalization_preserves_meaningful_parameters():

    url = "https://example.com/article?id=123"

    normalized = _normalize_url_for_deduplication(url)

    assert normalized == "https://example.com/article?id=123"


def test_url_normalization_preserves_different_ids():

    first = _normalize_url_for_deduplication(
        "https://example.com/article?id=123"
    )

    second = _normalize_url_for_deduplication(
        "https://example.com/article?id=456"
    )

    assert first != second


def test_url_normalization_preserves_different_article_paths():

    first = _normalize_url_for_deduplication(
        "https://example.com/article-one"
    )

    second = _normalize_url_for_deduplication(
        "https://example.com/article-two"
    )

    assert first != second


def test_url_normalization_sorts_query_parameters():

    first = _normalize_url_for_deduplication(
        "https://example.com/article?a=1&b=2"
    )

    second = _normalize_url_for_deduplication(
        "https://example.com/article?b=2&a=1"
    )

    assert first == second


def test_url_normalization_removes_default_https_port():

    url = "https://example.com:443/article"

    normalized = _normalize_url_for_deduplication(url)

    assert normalized == "https://example.com/article"


# --------------------------------------------------
# INTEGRATION TESTS FOR DUPLICATE DETECTION
# --------------------------------------------------

def test_tracking_parameter_variations_are_duplicates():

    claim = make_claim()

    def fake_search(query, max_results):
        return [
            make_search_result(
                url="https://example.com/article"
            ),
            make_search_result(
                url=(
                    "https://example.com/article"
                    "?utm_source=newsletter"
                )
            ),
        ]

    results = retrieve_claim_evidence([claim], fake_search)

    assert len(results[0].evidence) == 1


def test_fragment_variations_are_duplicates():

    claim = make_claim()

    def fake_search(query, max_results):
        return [
            make_search_result(
                url="https://example.com/article#first"
            ),
            make_search_result(
                url="https://example.com/article#second"
            ),
        ]

    results = retrieve_claim_evidence([claim], fake_search)

    assert len(results[0].evidence) == 1


def test_www_variations_are_duplicates():

    claim = make_claim()

    def fake_search(query, max_results):
        return [
            make_search_result(
                url="https://example.com/article"
            ),
            make_search_result(
                url="https://www.example.com/article"
            ),
        ]

    results = retrieve_claim_evidence([claim], fake_search)

    assert len(results[0].evidence) == 1


def test_meaningful_query_parameter_variations_are_kept():

    claim = make_claim()

    def fake_search(query, max_results):
        return [
            make_search_result(
                url="https://example.com/article?id=123"
            ),
            make_search_result(
                url="https://example.com/article?id=456"
            ),
        ]

    results = retrieve_claim_evidence([claim], fake_search)

    assert len(results[0].evidence) == 2


def test_original_url_is_preserved_after_normalization():

    claim = make_claim()

    original_url = (
        "https://example.com/article?utm_source=newsletter"
    )

    results = retrieve_claim_evidence(
        [claim],
        lambda query, limit: [
            make_search_result(url=original_url)
        ],
    )

    assert str(results[0].evidence[0].source_url) == original_url


# --------------------------------------------------
# METADATA TESTS
# --------------------------------------------------

def test_publisher_domain_is_extracted():

    claim = make_claim()

    results = retrieve_claim_evidence(
        [claim],
        lambda query, limit: [
            make_search_result(
                url="https://www.example.com/article"
            )
        ],
    )

    assert results[0].evidence[0].publisher_domain == "example.com"


def test_search_rank_is_preserved():

    claim = make_claim()

    results = retrieve_claim_evidence(
        [claim],
        lambda query, limit: [
            make_search_result(rank=3)
        ],
    )

    assert results[0].evidence[0].rank == 3



def test_missing_search_rank_uses_original_position():

    claim = make_claim()

    results = retrieve_claim_evidence(
        [claim],
        lambda query, limit: [
            make_search_result(
                url="https://example.com/article-one",
                title="First result",
            ),
            make_search_result(
                url="https://example.com/article-two",
                title="Second result",
            ),
        ],
    )

    assert len(results[0].evidence) == 2
    assert results[0].evidence[0].rank == 1
    assert results[0].evidence[1].rank == 2
