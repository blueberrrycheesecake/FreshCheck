
import json

from app.config import settings
from app.schemas.claims import Claim
from app.schemas.volatility import (
    VolatilityResponse,
    VolatilityResult,
)
from app.services.llm_client import generate_structured


class VolatilityClassificationError(Exception):
    """Raised when volatility classification fails."""


VOLATILITY_INSTRUCTIONS = """
You are the volatility classification component of FreshCheck.

Classify how frequently the factual information in each claim
may change over time.

Use exactly three categories:

STATIC:
Information that is generally stable and rarely changes.
Examples include historical dates and established past events.

SLOW:
Information that may change over years or occasionally.
Examples include company leadership, university leadership,
and organizational headquarters.

FAST:
Information that may change frequently, over days, weeks
or months.
Examples include software versions, current prices,
weather and frequently updated statistics.

Rules:

1. Classify the volatility of the factual information,
   not whether the claim is true or false.
2. Do not determine whether the claim is currently valid.
3. Do not invent facts to justify the classification.
4. Consider the subject, relation and object together.
5. Preserve every original claim_id exactly.
6. Provide a short rationale explaining the category.
7. Confidence, if supplied, must be between 0 and 1.
8. Return exactly one classification per supplied claim.
9. Do not provide evidence, sources or freshness verdicts.
10. Do not omit any supplied claim.
11. Do not add claims that were not supplied.
12. Do not return a bare JSON array.

These categories are operational labels, not universal laws.
Use the most defensible category based on the nature of
the information.

OUTPUT FORMAT:

Return exactly one JSON object with a top-level property
named "classifications".

The "classifications" property must contain an array.

Every array item must contain:
- claim_id: the original claim ID as a string.
- volatility: exactly "static", "slow", or "fast".
- rationale: a short non-empty explanation.
- confidence: a number between 0 and 1, or null.

Example structure:

{
  "classifications": [
    {
      "claim_id": "C1",
      "volatility": "static",
      "rationale": "This describes an established physical principle.",
      "confidence": 0.95
    },
    {
      "claim_id": "C2",
      "volatility": "slow",
      "rationale": "Company leadership can change over time.",
      "confidence": 0.90
    }
  ]
}

The example is illustrative. Classify the actual supplied claims.

Return JSON only. Do not include Markdown fences,
explanations outside the JSON object, or additional properties.
"""


def classify_volatility(
    claims: list[Claim],
) -> list[VolatilityResult]:
    """Classify the temporal volatility of extracted claims."""

    if not claims:
        return []

    input_claims = [
        {
            "claim_id": claim.claim_id,
            "claim": (
                claim.normalized_claim
                or claim.original_span
            ),
            "subject": claim.subject,
            "relation": claim.relation,
            "object": claim.object,
            "qualifiers": claim.qualifiers,
        }
        for claim in claims
    ]

    prompt = (
        VOLATILITY_INSTRUCTIONS
        + "\n\nCLAIMS:\n"
        + json.dumps(input_claims, ensure_ascii=False)
    )

    try:
        response = generate_structured(
            prompt=prompt,
            response_model=VolatilityResponse,
        )

    except Exception as exc:
        raise VolatilityClassificationError(
            f"Volatility classification failed: {exc}"
        ) from exc

    expected_ids = [claim.claim_id for claim in claims]

    returned_ids = [
        item.claim_id for item in response.classifications
    ]

    if (
        len(returned_ids) != len(set(returned_ids))
        or set(returned_ids) != set(expected_ids)
    ):
        raise VolatilityClassificationError(
            "The model returned missing, duplicate or "
            "unexpected claim IDs."
        )

    results_by_id = {
        item.claim_id: item
        for item in response.classifications
    }

    return [
        VolatilityResult(
            claim_id=claim.claim_id,
            volatility=results_by_id[claim.claim_id].volatility,
            rationale=results_by_id[claim.claim_id].rationale,
            confidence=results_by_id[claim.claim_id].confidence,
            model_name=settings.llm_model,
        )
        for claim in claims
    ]
