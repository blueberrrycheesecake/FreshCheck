
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.evidence import (
    EvidenceRecord,
    EvidenceRetrievalResult,
)


SourceCategory = Literal[
    "official_organization",
    "government",
    "academic_institution_hosted",
    "academic_publisher",
    "news",
    "educational",
    "hosting_platform",
    "unknown",
]


class SourceAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    claim_id: str
    source_url: str
    domain: str
    category: SourceCategory
    classification_reason: str = Field(min_length=1)
    requires_manual_review: bool = True


DOMAIN_REGISTRY: dict[str, tuple[SourceCategory, str]] = {
    # Official organizations
    "microsoft.com": (
        "official_organization",
        "Domain belongs to Microsoft.",
    ),
    "apple.com": (
        "official_organization",
        "Domain belongs to Apple.",
    ),
    "who.int": (
        "official_organization",
        "Domain belongs to the World Health Organization.",
    ),

    # Government organizations
    "nasa.gov": (
        "government",
        "Domain is associated with NASA.",
    ),
    "sec.gov": (
        "government",
        "Domain belongs to the United States Securities and Exchange Commission.",
    ),
    "nist.gov": (
        "government",
        "Domain belongs to the United States National Institute of Standards and Technology.",
    ),
    "nih.gov": (
        "government",
        "Domain belongs to the United States National Institutes of Health.",
    ),
    "cdc.gov": (
        "government",
        "Domain belongs to the United States Centers for Disease Control and Prevention.",
    ),
    "pubmed.ncbi.nlm.nih.gov": (
        "government",
        "PubMed is operated by the United States National Library of Medicine.",
    ),

    # Academic institutions and publishers
    "uwm.edu": (
        "academic_institution_hosted",
        "Domain is associated with the University of Wisconsin-Milwaukee. "
        "Academic hosting does not establish page authority.",
    ),
    "nature.com": (
        "academic_publisher",
        "Domain belongs to the Nature publishing platform. "
        "The individual page still needs to be assessed.",
    ),
    "science.org": (
        "academic_publisher",
        "Domain belongs to the publisher of Science.",
    ),
    "sciencedirect.com": (
        "academic_publisher",
        "Domain belongs to Elsevier's ScienceDirect platform.",
    ),
    "springer.com": (
        "academic_publisher",
        "Domain belongs to Springer.",
    ),

    # News organizations
    "reuters.com": (
        "news",
        "Domain belongs to Reuters.",
    ),
    "apnews.com": (
        "news",
        "Domain belongs to the Associated Press.",
    ),

    # Educational providers
    "vedantu.com": (
        "educational",
        "Domain belongs to an educational content provider.",
    ),

    # Hosting platforms
    "terabox.com": (
        "hosting_platform",
        "Domain is associated with a file-hosting platform. "
        "The original publisher may not be established.",
    ),
}


def extract_domain(source_url: str) -> str:
    if not isinstance(source_url, str) or not source_url.strip():
        raise ValueError("Source URL must be a non-empty string.")

    parsed = urlparse(source_url.strip())

    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("Source URL must use HTTP or HTTPS.")

    if not parsed.hostname:
        raise ValueError("Source URL must contain a valid hostname.")

    domain = parsed.hostname.lower().rstrip(".")

    if domain.startswith("www."):
        domain = domain[4:]

    return domain


def classify_domain(
    domain: str,
) -> tuple[SourceCategory, str]:

    if not isinstance(domain, str) or not domain.strip():
        raise ValueError("Domain must be a non-empty string.")

    normalized = domain.lower().strip().rstrip(".")

    if normalized.startswith("www."):
        normalized = normalized[4:]

    for registered_domain, classification in DOMAIN_REGISTRY.items():
        if (
            normalized == registered_domain
            or normalized.endswith("." + registered_domain)
        ):
            return classification

    return (
        "unknown",
        "The domain is not present in FreshCheck's current curated "
        "registry. Its publisher and suitability have not yet been assessed.",
    )


def assess_evidence_source(
    evidence: EvidenceRecord,
) -> SourceAssessment:

    if not isinstance(evidence, EvidenceRecord):
        raise TypeError("A valid EvidenceRecord is required.")

    source_url = str(evidence.source_url)
    domain = extract_domain(source_url)

    category, reason = classify_domain(domain)

    return SourceAssessment(
        evidence_id=evidence.evidence_id,
        claim_id=evidence.claim_id,
        source_url=source_url,
        domain=domain,
        category=category,
        classification_reason=reason,
        requires_manual_review=True,
    )


def assess_evidence_sources(
    evidence_records: list[EvidenceRecord],
) -> list[SourceAssessment]:

    if not isinstance(evidence_records, list):
        raise TypeError("evidence_records must be a list.")

    assessments = []

    for evidence in evidence_records:
        assessments.append(assess_evidence_source(evidence))

    return assessments


def assess_retrieval_results(
    retrieval_results: list[EvidenceRetrievalResult],
) -> list[SourceAssessment]:
    """
    Assess all evidence records returned by the retrieval service.

    Evidence is not removed or modified. The returned assessments
    are separate objects linked by evidence_id and claim_id.
    """

    if not isinstance(retrieval_results, list):
        raise TypeError("retrieval_results must be a list.")

    all_evidence = []

    for result in retrieval_results:
        if not isinstance(result, EvidenceRetrievalResult):
            raise TypeError(
                "Every item must be an EvidenceRetrievalResult."
            )

        all_evidence.extend(result.evidence)

    return assess_evidence_sources(all_evidence)
