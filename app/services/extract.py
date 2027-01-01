
import json

from app.schemas.claims import (
    Claim,
    ClaimExtractionResponse,
    ClaimExtractionResult,
)

from app.services.llm_client import generate_structured


class ClaimExtractionError(Exception):
    """Raised when claim extraction cannot be completed."""


EXTRACTION_INSTRUCTIONS = """
You are the claim extraction component of FreshCheck.

Your task is to extract factual claims from the submitted text.

CORE RULES:

1. Split compound sentences into separate atomic factual claims.
2. Preserve the exact original text span for every claim.
3. Never paraphrase, rewrite, summarize, correct, or reconstruct
   the original_span.
4. Every original_span MUST be a contiguous substring copied
   character-for-character from the submitted text.
5. Do not add words to original_span, even when they are
   grammatically necessary to make a clause into a standalone
   sentence.
6. When a compound sentence shares a subject across multiple
   clauses, repeat the subject in the structured "subject"
   field, but do not insert it into original_span if it does
   not occur in that clause.
7. Preserve names, dates, numbers, units and qualifiers.
8. Preserve negation. For example, 'Company X does not operate
   in India' must not become 'Company X operates in India'.
9. Preserve uncertainty words such as 'approximately',
   'possibly', 'may', and 'allegedly'.
10. Do not convert opinions, instructions, questions or
    recommendations into factual claims.
11. Do not resolve ambiguous pronouns by guessing.
12. Keep historical claims distinct from current claims.
13. Return claims in the same order in which they appear.
14. If there are no factual claims, return an empty claims list.

IMPORTANT EXAMPLE:

Submitted text:
"NASA was established in 1958 and is headquartered in
Washington, D.C."

Correct output:
{
  "claims": [
    {
      "original_span": "NASA was established in 1958",
      "subject": "NASA",
      "relation": "was established in",
      "object": "1958",
      "claim_type": "historical_event",
      "qualifiers": []
    },
    {
      "original_span": "is headquartered in Washington, D.C.",
      "subject": "NASA",
      "relation": "is headquartered in",
      "object": "Washington, D.C.",
      "claim_type": "current_location",
      "qualifiers": []
    }
  ]
}

The second original_span does not contain the word NASA because
NASA does not appear in that exact clause. The subject field
still identifies NASA as the subject.

For each claim, provide:

- original_span
- subject
- relation
- object
- claim_type
- qualifiers
- extraction_confidence (optional, between 0 and 1)

Do not provide evidence, sources, URLs or freshness verdicts.

OUTPUT FORMAT:

Your response MUST be one JSON object.

The JSON object MUST contain exactly one top-level property:
"claims"

The value of "claims" MUST be an array of extracted claim objects.

Do NOT return a bare JSON array.
Do NOT put the claims directly at the top level.
Do NOT wrap the JSON in Markdown code fences.
Do NOT include explanations or additional text.

Return only the JSON object.
"""


def extract_claims(text: str) -> ClaimExtractionResult:
    """
    Extract atomic factual claims from submitted text.

    The model identifies claims.
    Python validates their original text spans and assigns IDs.
    """

    if not isinstance(text, str):
        raise ClaimExtractionError(
            "Input must be a text string."
        )

    if not text.strip():
        raise ClaimExtractionError(
            "Cannot extract claims from empty text."
        )

    prompt = (
        EXTRACTION_INSTRUCTIONS
        + "\n\nSUBMITTED TEXT:\n"
        + json.dumps(text, ensure_ascii=False)
    )

    try:
        model_result = generate_structured(
            prompt=prompt,
            response_model=ClaimExtractionResponse,
        )

    except Exception as exc:
        raise ClaimExtractionError(
            f"Claim extraction failed: {exc}"
        ) from exc

    validated_claims = []
    search_position = 0

    for index, draft in enumerate(model_result.claims, start=1):

        # original_span must be an exact, contiguous substring
        # of the submitted text, in the original claim order.
        start = text.find(
            draft.original_span,
            search_position,
        )

        if start == -1:
            raise ClaimExtractionError(
                "An extracted original_span could not be "
                "matched exactly to the submitted text: "
                f"{draft.original_span!r}"
            )

        end = start + len(draft.original_span)

        validated_claims.append(
            Claim(
                claim_id=f"C{index}",
                original_span=draft.original_span,
                start_char=start,
                end_char=end,
                normalized_claim=None,
                subject=draft.subject,
                relation=draft.relation,
                object=draft.object,
                claim_type=draft.claim_type,
                qualifiers=draft.qualifiers,
                extraction_confidence=draft.extraction_confidence,
            )
        )

        search_position = end

    return ClaimExtractionResult(
        claims=validated_claims
    )
