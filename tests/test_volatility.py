
import pytest

from app.schemas.claims import Claim
from app.schemas.volatility import (
    VolatilityDraft,
    VolatilityResponse,
)

from app.services.volatility import (
    classify_volatility,
    VolatilityClassificationError,
)


def make_claim(claim_id, original_span):
    return Claim(
        claim_id=claim_id,
        original_span=original_span,
        start_char=0,
        end_char=len(original_span),
        subject="Example subject",
        relation="has property",
        object="Example object",
        claim_type="general_fact",
    )


def make_draft(
    claim_id,
    volatility,
    rationale="Classification based on the nature of the information.",
):
    return VolatilityDraft(
        claim_id=claim_id,
        volatility=volatility,
        rationale=rationale,
        confidence=0.9,
    )


def mock_response(monkeypatch, drafts):
    response = VolatilityResponse(
        classifications=drafts
    )

    monkeypatch.setattr(
        "app.services.volatility.generate_structured",
        lambda **kwargs: response,
    )


def test_static_classification(monkeypatch):
    claims = [
        make_claim("C1", "World War II ended in 1945.")
    ]

    mock_response(
        monkeypatch,
        [make_draft("C1", "static")],
    )

    result = classify_volatility(claims)

    assert result[0].volatility == "static"


def test_slow_classification(monkeypatch):
    claims = [
        make_claim("C1", "Person A is the CEO of Company B.")
    ]

    mock_response(
        monkeypatch,
        [make_draft("C1", "slow")],
    )

    result = classify_volatility(claims)

    assert result[0].volatility == "slow"


def test_fast_classification(monkeypatch):
    claims = [
        make_claim("C1", "The latest software version is 5.2.")
    ]

    mock_response(
        monkeypatch,
        [make_draft("C1", "fast")],
    )

    result = classify_volatility(claims)

    assert result[0].volatility == "fast"


def test_multiple_claims_preserve_order(monkeypatch):
    claims = [
        make_claim("C1", "A historical event occurred."),
        make_claim("C2", "A company has a CEO."),
        make_claim("C3", "The current price is 100."),
    ]

    mock_response(
        monkeypatch,
        [
            make_draft("C3", "fast"),
            make_draft("C1", "static"),
            make_draft("C2", "slow"),
        ],
    )

    result = classify_volatility(claims)

    assert [item.claim_id for item in result] == [
        "C1", "C2", "C3"
    ]

    assert [item.volatility for item in result] == [
        "static", "slow", "fast"
    ]


def test_empty_claim_list():
    assert classify_volatility([]) == []


def test_missing_claim_id_is_rejected(monkeypatch):
    claims = [
        make_claim("C1", "Example claim.")
    ]

    mock_response(
        monkeypatch,
        [make_draft("C2", "static")],
    )

    with pytest.raises(VolatilityClassificationError):
        classify_volatility(claims)


def test_duplicate_claim_ids_are_rejected(monkeypatch):
    claims = [
        make_claim("C1", "First claim."),
        make_claim("C2", "Second claim."),
    ]

    mock_response(
        monkeypatch,
        [
            make_draft("C1", "static"),
            make_draft("C1", "slow"),
        ],
    )

    with pytest.raises(VolatilityClassificationError):
        classify_volatility(claims)


def test_model_failure_is_reported(monkeypatch):
    claims = [
        make_claim("C1", "Example claim.")
    ]

    def failing_model(**kwargs):
        raise RuntimeError("Simulated model failure")

    monkeypatch.setattr(
        "app.services.volatility.generate_structured",
        failing_model,
    )

    with pytest.raises(VolatilityClassificationError):
        classify_volatility(claims)


def test_rationale_and_confidence_are_preserved(monkeypatch):
    claims = [
        make_claim("C1", "The current software version is 5.2.")
    ]

    mock_response(
        monkeypatch,
        [
            make_draft(
                "C1",
                "fast",
                "Software versions can change frequently.",
            )
        ],
    )

    result = classify_volatility(claims)

    assert result[0].rationale == (
        "Software versions can change frequently."
    )
    assert result[0].confidence == 0.9


def test_invalid_volatility_label_is_rejected():
    with pytest.raises(Exception):
        VolatilityDraft(
            claim_id="C1",
            volatility="medium",
            rationale="Invalid category.",
        )
