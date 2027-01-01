
import pytest

from unittest.mock import patch

from app.schemas.claims import (
    Claim,
    NormalizedClaimDraft,
    ClaimNormalizationResponse,
)

from app.services.normalize import (
    normalize_claims,
    ClaimNormalizationError,
)


def make_claim(
    claim_id="C1",
    original_span="Google released Gemini.",
):
    return Claim(
        claim_id=claim_id,
        original_span=original_span,
        start_char=0,
        end_char=len(original_span),
        subject="Google",
        relation="released",
        object="Gemini",
        claim_type="product_release",
        qualifiers=[],
    )


def make_response(
    claim_id="C1",
    normalized_claim="Google released Gemini.",
    subject="Google",
    relation="released",
    object="Gemini",
    qualifiers=None,
    uncertain=False,
    note=None,
):
    return ClaimNormalizationResponse(
        claims=[
            NormalizedClaimDraft(
                claim_id=claim_id,
                normalized_claim=normalized_claim,
                subject=subject,
                relation=relation,
                object=object,
                qualifiers=qualifiers or [],
                normalization_uncertain=uncertain,
                normalization_note=note,
            )
        ]
    )


@patch("app.services.normalize.generate_structured")
def test_basic_normalization(mock_llm):

    mock_llm.return_value = make_response(
        normalized_claim="Google released Gemini."
    )

    result = normalize_claims([make_claim()])

    assert result.claims[0].normalized_claim == (
        "Google released Gemini."
    )
    assert result.claims[0].normalization_uncertain is False


@patch("app.services.normalize.generate_structured")
def test_uncertain_normalization_preserves_original(mock_llm):

    mock_llm.return_value = make_response(
        normalized_claim="Something was released.",
        uncertain=True,
        note="The subject is ambiguous.",
    )

    result = normalize_claims([make_claim()])

    claim = result.claims[0]

    assert claim.normalized_claim == claim.original_span
    assert claim.normalization_uncertain is True
    assert claim.normalization_note == "The subject is ambiguous."


@patch("app.services.normalize.generate_structured")
def test_negation_is_preserved(mock_llm):

    claim = make_claim(
        original_span="Google did not release Gemini."
    )

    claim = claim.model_copy(
        update={
            "subject": "Google",
            "relation": "did not release",
            "object": "Gemini",
        }
    )

    mock_llm.return_value = make_response(
        normalized_claim="Google did not release Gemini.",
        relation="did not release",
    )

    result = normalize_claims([claim])

    assert "not" in result.claims[0].normalized_claim.lower()
    assert result.claims[0].relation == "did not release"


@patch("app.services.normalize.generate_structured")
def test_qualifiers_are_preserved(mock_llm):

    claim = make_claim()

    mock_llm.return_value = make_response(
        normalized_claim="Google released Gemini in 2023.",
        qualifiers=["in 2023"],
    )

    result = normalize_claims([claim])

    assert result.claims[0].qualifiers == ["in 2023"]


def test_empty_claim_list():

    result = normalize_claims([])

    assert result.claims == []


@patch("app.services.normalize.generate_structured")
def test_multiple_claims_preserve_input_order(mock_llm):

    first = make_claim("C1")
    second = make_claim(
        "C2",
        "Microsoft released Copilot."
    )

    second = second.model_copy(
        update={
            "subject": "Microsoft",
            "object": "Copilot",
        }
    )

    mock_llm.return_value = ClaimNormalizationResponse(
        claims=[
            NormalizedClaimDraft(
                claim_id="C2",
                normalized_claim="Microsoft released Copilot.",
                subject="Microsoft",
                relation="released",
                object="Copilot",
            ),
            NormalizedClaimDraft(
                claim_id="C1",
                normalized_claim="Google released Gemini.",
                subject="Google",
                relation="released",
                object="Gemini",
            ),
        ]
    )

    result = normalize_claims([first, second])

    assert [c.claim_id for c in result.claims] == ["C1", "C2"]


@patch("app.services.normalize.generate_structured")
def test_missing_claim_id_is_rejected(mock_llm):

    mock_llm.return_value = ClaimNormalizationResponse(
        claims=[]
    )

    with pytest.raises(ClaimNormalizationError):
        normalize_claims([make_claim()])


@patch("app.services.normalize.generate_structured")
def test_duplicate_claim_ids_are_rejected(mock_llm):

    mock_llm.return_value = ClaimNormalizationResponse(
        claims=[
            make_response().claims[0],
            make_response().claims[0],
        ]
    )

    with pytest.raises(ClaimNormalizationError):
        normalize_claims([make_claim()])


@patch("app.services.normalize.generate_structured")
def test_model_failure_is_handled(mock_llm):

    mock_llm.side_effect = RuntimeError("Test failure")

    with pytest.raises(ClaimNormalizationError):
        normalize_claims([make_claim()])


@patch("app.services.normalize.generate_structured")
def test_model_response_is_validated(mock_llm):

    mock_llm.return_value = make_response(
        normalized_claim="Google released Gemini.",
        subject="Google",
        relation="released",
        object="Gemini",
    )

    result = normalize_claims([make_claim()])

    claim = result.claims[0]

    assert claim.subject == "Google"
    assert claim.relation == "released"
    assert claim.object == "Gemini"


@patch("app.services.normalize.generate_structured")
def test_original_span_and_positions_are_preserved(mock_llm):

    original = make_claim()

    mock_llm.return_value = make_response()

    result = normalize_claims([original])

    claim = result.claims[0]

    assert claim.original_span == original.original_span
    assert claim.start_char == original.start_char
    assert claim.end_char == original.end_char
