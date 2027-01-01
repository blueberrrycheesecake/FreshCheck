
import json

from app.schemas.claims import (
    Claim,
    ClaimExtractionResult,
    ClaimNormalizationResponse,
)

from app.services.llm_client import generate_structured


class ClaimNormalizationError(Exception):
    """Raised when claim normalization cannot be completed."""


NORMALIZATION_INSTRUCTIONS = """
You are the claim normalization component of FreshCheck.

Your task is to normalize already-extracted factual claims.

The goal is to express each claim in a clear, consistent,
self-contained form without changing its meaning.

RULES:

1. Preserve the original factual meaning.
2. Do not introduce facts that are not present in the input.
3. Do not change names, dates, numbers, units or entities.
4. Preserve negation exactly.
5. Preserve uncertainty words such as approximately,
   possibly, may and allegedly.
6. Preserve conditions and qualifiers.

7. Examine every subject and object for pronouns,
   abbreviated references and descriptions that refer
   to entities mentioned earlier in the context.

8. If the context identifies exactly one unambiguous
   antecedent, replace the reference with the full
   entity name in normalized_claim and in the
   corresponding subject or object field.

9. If multiple possible antecedents exist, or the
   reference cannot be established confidently,
   preserve the original wording and set
   normalization_uncertain to true.

10. Never resolve a reference by relying on outside
    knowledge or assumptions not supported by the context.

11. Do not guess missing information.
12. Do not add evidence, sources or freshness verdicts.
13. Return exactly one normalized claim for each input claim.
14. Preserve the original claim IDs and their order.

REFERENCE RESOLUTION EXAMPLE:

Context:
"NASA launched the James Webb Space Telescope.
The telescope observes the universe in infrared wavelengths."

Input claim:
subject = "The telescope"
relation = "observes"
object = "the universe"
qualifiers = ["in infrared wavelengths"]

Expected normalized_claim:
"The James Webb Space Telescope observes the universe
in infrared wavelengths."

Expected subject:
"The James Webb Space Telescope"

Expected normalization_uncertain:
false

IMPORTANT: Only resolve a reference when its antecedent
is unambiguous from the supplied context.

For uncertain normalization:

- Preserve the original subject, relation, object
  and qualifiers.
- Use the original claim wording as normalized_claim.
- Set normalization_uncertain to true.
- Explain the uncertainty in normalization_note.

For successful normalization:

- Provide a clear normalized_claim.
- Set normalization_uncertain to false.
- Use null for normalization_note if no explanation is needed.

For each normalized claim, provide ALL of these fields:

- claim_id
- normalized_claim
- subject
- relation
- object
- qualifiers
- normalization_uncertain
- normalization_note

IMPORTANT OUTPUT FORMAT:

Return exactly one JSON object with one top-level
property named "claims".

The "claims" property must contain an array.

Each item in the array must contain exactly these fields:

{
  "claim_id": "C1",
  "normalized_claim": "The normalized factual claim.",
  "subject": "Subject",
  "relation": "Relation",
  "object": "Object",
  "qualifiers": [],
  "normalization_uncertain": false,
  "normalization_note": null
}

The example above illustrates the structure only.
Use the actual information from each supplied claim.

Do NOT return a bare JSON array.
Do NOT omit required fields.
Do NOT add fields such as claim_type or extraction_confidence.
Do NOT wrap the response in Markdown code fences.
Do NOT include explanations or additional text.

Return only the JSON object.
"""


def normalize_claims(
    claims: list[Claim],
    context: str = "",
) -> ClaimExtractionResult:
    """
    Normalize extracted claims while preserving their meaning.

    The LLM proposes normalized representations.
    Python validates claim IDs and protects uncertain claims.
    """

    if not isinstance(claims, list):
        raise ClaimNormalizationError(
            "Claims must be provided as a list."
        )

    if not claims:
        return ClaimExtractionResult(claims=[])

    if any(not isinstance(claim, Claim) for claim in claims):
        raise ClaimNormalizationError(
            "Every item must be a valid Claim object."
        )

    if not isinstance(context, str):
        raise ClaimNormalizationError(
            "Context must be a text string."
        )

    input_ids = [claim.claim_id for claim in claims]

    if len(input_ids) != len(set(input_ids)):
        raise ClaimNormalizationError(
            "Input claims contain duplicate claim IDs."
        )

    claim_data = [
        {
            "claim_id": claim.claim_id,
            "original_span": claim.original_span,
            "subject": claim.subject,
            "relation": claim.relation,
            "object": claim.object,
            "claim_type": claim.claim_type,
            "qualifiers": claim.qualifiers,
        }
        for claim in claims
    ]

    prompt = (
        NORMALIZATION_INSTRUCTIONS
        + "\n\nCONTEXT:\n"
        + json.dumps(context, ensure_ascii=False)
        + "\n\nCLAIMS:\n"
        + json.dumps(claim_data, ensure_ascii=False)
    )

    try:
        model_result = generate_structured(
            prompt=prompt,
            response_model=ClaimNormalizationResponse,
        )

    except Exception as exc:
        raise ClaimNormalizationError(
            f"Claim normalization failed: {exc}"
        ) from exc

    returned_ids = [
        item.claim_id for item in model_result.claims
    ]

    if len(returned_ids) != len(set(returned_ids)):
        raise ClaimNormalizationError(
            "Model returned duplicate claim IDs."
        )

    if set(returned_ids) != set(input_ids):
        raise ClaimNormalizationError(
            "Model response contains missing or unexpected claim IDs."
        )

   
    normalized_by_id = {
        item.claim_id: item
        for item in model_result.claims
    }

    final_claims = []

    for claim in claims:

        draft = normalized_by_id[claim.claim_id]

        if draft.normalization_uncertain:

            # Protect the original meaning when uncertain.
            updated_claim = claim.model_copy(
                update={
                    "normalized_claim": claim.original_span,
                    "normalization_uncertain": True,
                    "normalization_note": (
                        draft.normalization_note
                        or "The model could not normalize this claim confidently."
                    ),
                }
            )

        else:

            updated_claim = claim.model_copy(
                update={
                    "normalized_claim": draft.normalized_claim,
                    "subject": draft.subject,
                    "relation": draft.relation,
                    "object": draft.object,
                    "qualifiers": draft.qualifiers,
                    "normalization_uncertain": False,
                    "normalization_note": draft.normalization_note,
                }
            )

        final_claims.append(updated_claim)

    return ClaimExtractionResult(
        claims=final_claims
    )
