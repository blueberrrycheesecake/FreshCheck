
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import (
    parse_qsl,
    urlencode,
    urlparse,
    urlunparse,
)

from pydantic import ValidationError

from app.schemas.claims import Claim
from app.schemas.evidence import (
    SearchResult,
    EvidenceRecord,
    EvidenceRetrievalResult,
)


class EvidenceRetrievalError(Exception):
    """Raised when evidence retrieval cannot be completed."""


SearchFunction = Callable[[str, int], list[SearchResult]]


# Parameters commonly used for advertising and traffic tracking.
TRACKING_PARAMETERS = {
    "gclid",
    "fbclid",
    "msclkid",
    "dclid",
    "yclid",
    "mc_cid",
    "mc_eid",
}


def build_search_query(claim: Claim) -> str:
    """Build a search query from the normalized claim."""

    claim_text = (
        claim.normalized_claim
        if claim.normalized_claim and not claim.normalization_uncertain
        else claim.original_span
    )

    return " ".join(claim_text.split())


def _validate_search_result(result: SearchResult) -> bool:
    """Accept only HTTP or HTTPS source URLs."""

    parsed = urlparse(str(result.source_url))

    return (
        parsed.scheme in {"http", "https"}
        and bool(parsed.netloc)
    )


def _extract_publisher_domain(source_url: str) -> str | None:
    """Extract the hostname from a source URL."""

    parsed = urlparse(source_url)

    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None

    domain = parsed.hostname.lower().rstrip(".")

    if domain.startswith("www."):
        domain = domain[4:]

    return domain or None


def _normalize_url_for_deduplication(source_url: str) -> str:
    """
    Normalize a URL for duplicate detection only.

    The original source URL is retained in EvidenceRecord.

    Meaningful query parameters are preserved. Only known tracking
    parameters and parameters beginning with utm_ are removed.
    """

    parsed = urlparse(source_url)

    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("A valid HTTP or HTTPS URL is required.")

    scheme = parsed.scheme.lower()

    hostname = parsed.hostname.lower().rstrip(".")

    if hostname.startswith("www."):
        hostname = hostname[4:]

    # Reconstruct the network location safely.
    if ":" in hostname:
        hostname = f"[{hostname}]"

    port = parsed.port

    if port is not None:
        if not (
            (scheme == "http" and port == 80)
            or (scheme == "https" and port == 443)
        ):
            hostname = f"{hostname}:{port}"

    query_parameters = parse_qsl(
        parsed.query,
        keep_blank_values=True,
    )

    filtered_parameters = [
        (key, value)
        for key, value in query_parameters
        if (
            not key.lower().startswith("utm_")
            and key.lower() not in TRACKING_PARAMETERS
        )
    ]

    # Sorting makes parameter ordering irrelevant for deduplication.
    filtered_parameters.sort()

    normalized_query = urlencode(filtered_parameters, doseq=True)

    normalized = urlunparse(
        (
            scheme,
            hostname,
            parsed.path or "/",
            parsed.params,
            normalized_query,
            "",
        )
    )

    return normalized


def retrieve_claim_evidence(
    claims: list[Claim],
    search_function: SearchFunction,
    max_results: int = 5,
) -> list[EvidenceRetrievalResult]:
    """
    Retrieve candidate external evidence for each claim.

    This function does not decide whether evidence supports
    or contradicts a claim.

    Duplicate URLs are detected using conservative normalization.
    Original URLs are preserved in the evidence records.
    """

    if not isinstance(claims, list):
        raise EvidenceRetrievalError(
            "Claims must be provided as a list."
        )

    if not callable(search_function):
        raise EvidenceRetrievalError(
            "A valid search function must be provided."
        )

    if (
        not isinstance(max_results, int)
        or isinstance(max_results, bool)
        or max_results < 1
        or max_results > 20
    ):
        raise EvidenceRetrievalError(
            "max_results must be an integer between 1 and 20."
        )

    if any(not isinstance(claim, Claim) for claim in claims):
        raise EvidenceRetrievalError(
            "Every item must be a valid Claim object."
        )

    claim_ids = [claim.claim_id for claim in claims]

    if len(claim_ids) != len(set(claim_ids)):
        raise EvidenceRetrievalError(
            "Input claims contain duplicate claim IDs."
        )

    results = []

    for claim in claims:

        query = build_search_query(claim)

        try:
            search_results = search_function(
                query,
                max_results
            )

            if not isinstance(search_results, list):
                raise EvidenceRetrievalError(
                    "Search provider must return a list."
                )

            evidence_records = []
            seen_urls = set()

            for position, item in enumerate(search_results, start=1):

                if not isinstance(item, SearchResult):
                    try:
                        item = SearchResult.model_validate(item)
                    except ValidationError:
                        continue

                if not _validate_search_result(item):
                    continue

                original_url = str(item.source_url)

                try:
                    normalized_url = (
                        _normalize_url_for_deduplication(original_url)
                    )
                except ValueError:
                    continue

                if normalized_url in seen_urls:
                    continue

                seen_urls.add(normalized_url)

                publisher_domain = _extract_publisher_domain(
                    original_url
                )

                result_rank = (
                    item.rank
                    if item.rank is not None
                    else position
                )

                evidence_records.append(
                    EvidenceRecord(
                        evidence_id=(
                            f"{claim.claim_id}-E"
                            f"{len(evidence_records) + 1}"
                        ),
                        claim_id=claim.claim_id,
                        source_url=item.source_url,
                        source_title=item.source_title,
                        snippet=item.snippet,
                        publisher_domain=publisher_domain,
                        published_at=item.published_at,
                        updated_at=item.updated_at,
                        retrieved_at=item.retrieved_at or datetime.now(timezone.utc),
                        source_type=item.source_type or "unknown",
                        rank=result_rank,
                    )
                )

            results.append(
                EvidenceRetrievalResult(
                    claim_id=claim.claim_id,
                    query=query,
                    evidence=evidence_records,
                    retrieval_status=(
                        "success" if evidence_records else "no_results"
                    ),
                )
            )

        except Exception as exc:

            results.append(
                EvidenceRetrievalResult(
                    claim_id=claim.claim_id,
                    query=query,
                    evidence=[],
                    retrieval_status="error",
                    error_message=str(exc),
                )
            )

    return results
