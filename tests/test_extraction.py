
import pytest

from app.schemas.claims import (
    ClaimDraft,
    ClaimExtractionResponse,
)

from app.services.extract import (
    extract_claims,
    ClaimExtractionError,
)


def make_response(*claims):
    return ClaimExtractionResponse(
        claims=list(claims)
    )


def make_claim(
    original_span,
    subject="Microsoft",
    relation="founded in",
    obj="1975",
    claim_type="historical_event",
    qualifiers=None,
):
    return ClaimDraft(
        original_span=original_span,
        subject=subject,
        relation=relation,
        object=obj,
        claim_type=claim_type,
        qualifiers=qualifiers or [],
    )


def test_extract_multiple_claims(monkeypatch):

    text = (
        "Microsoft was founded in 1975. "
        "It is headquartered in Washington."
    )

    response = make_response(
        make_claim(
            "Microsoft was founded in 1975.",
            subject="Microsoft",
            relation="founded in",
            obj="1975",
        ),
        make_claim(
            "It is headquartered in Washington.",
            subject="It",
            relation="headquartered in",
            obj="Washington",
            claim_type="current_location",
        ),
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    result = extract_claims(text)

    assert len(result.claims) == 2
    assert result.claims[0].claim_id == "C1"
    assert result.claims[1].claim_id == "C2"


def test_original_spans_are_preserved(monkeypatch):

    text = "Microsoft was founded in 1975."

    response = make_response(
        make_claim(text)
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    result = extract_claims(text)
    claim = result.claims[0]

    assert text[claim.start_char:claim.end_char] == text
    assert claim.original_span == text


def test_dates_are_preserved(monkeypatch):

    text = "The agreement was signed on 12 March 2024."

    response = make_response(
        make_claim(
            text,
            subject="The agreement",
            relation="signed on",
            obj="12 March 2024",
            claim_type="dated_event",
            qualifiers=["12 March 2024"],
        )
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    result = extract_claims(text)

    assert "12 March 2024" in result.claims[0].original_span
    assert "12 March 2024" in result.claims[0].qualifiers


def test_negation_is_preserved(monkeypatch):

    text = "Company X does not operate in India."

    response = make_response(
        make_claim(
            text,
            subject="Company X",
            relation="does not operate in",
            obj="India",
            claim_type="current_operation",
            qualifiers=["not"],
        )
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    result = extract_claims(text)

    assert "not" in result.claims[0].original_span
    assert "not" in result.claims[0].relation


def test_numbers_and_qualifiers_are_preserved(monkeypatch):

    text = "The company operates in more than 100 countries."

    response = make_response(
        make_claim(
            text,
            subject="The company",
            relation="operates in",
            obj="100 countries",
            claim_type="current_operation",
            qualifiers=["more than"],
        )
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    result = extract_claims(text)

    assert "100" in result.claims[0].object
    assert "more than" in result.claims[0].qualifiers


def test_empty_input_is_rejected():

    with pytest.raises(ClaimExtractionError):
        extract_claims("   ")


def test_unmatched_original_span_is_rejected(monkeypatch):

    text = "Microsoft was founded in 1975."

    response = make_response(
        make_claim(
            "Microsoft was founded in 1980."
        )
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    with pytest.raises(ClaimExtractionError):
        extract_claims(text)


def test_no_claims_returns_empty_list(monkeypatch):

    response = make_response()

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    result = extract_claims(
        "Please provide a recommendation."
    )

    assert result.claims == []


def test_model_failure_is_reported(monkeypatch):

    def failing_model(**kwargs):
        raise RuntimeError("Simulated provider failure")

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        failing_model,
    )

    with pytest.raises(ClaimExtractionError):
        extract_claims("Microsoft was founded in 1975.")


def test_compound_sentence_with_shared_subject(monkeypatch):

    text = (
        "NASA was established in 1958 and is headquartered "
        "in Washington, D.C."
    )

    response = make_response(
        make_claim(
            "NASA was established in 1958",
            subject="NASA",
            relation="was established in",
            obj="1958",
            claim_type="historical_event",
        ),
        make_claim(
            "is headquartered in Washington, D.C.",
            subject="NASA",
            relation="is headquartered in",
            obj="Washington, D.C.",
            claim_type="current_location",
        ),
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    result = extract_claims(text)

    assert len(result.claims) == 2

    first, second = result.claims

    assert first.original_span == "NASA was established in 1958"
    assert second.original_span == "is headquartered in Washington, D.C."

    assert first.subject == "NASA"
    assert second.subject == "NASA"

    assert text[first.start_char:first.end_char] == first.original_span
    assert text[second.start_char:second.end_char] == second.original_span

    assert first.end_char <= second.start_char


def test_paraphrased_compound_clause_is_rejected(monkeypatch):

    text = (
        "NASA was established in 1958 and is headquartered "
        "in Washington, D.C."
    )

    response = make_response(
        make_claim(
            "NASA was established in 1958",
            subject="NASA",
            relation="was established in",
            obj="1958",
        ),
        make_claim(
            "NASA is headquartered in Washington, D.C.",
            subject="NASA",
            relation="is headquartered in",
            obj="Washington, D.C.",
            claim_type="current_location",
        ),
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    with pytest.raises(ClaimExtractionError):
        extract_claims(text)


def test_claims_must_appear_in_original_order(monkeypatch):

    text = (
        "Microsoft was founded in 1975. "
        "Apple was founded in 1976."
    )

    response = make_response(
        make_claim(
            "Apple was founded in 1976.",
            subject="Apple",
            relation="founded in",
            obj="1976",
        ),
        make_claim(
            "Microsoft was founded in 1975.",
            subject="Microsoft",
            relation="founded in",
            obj="1975",
        ),
    )

    monkeypatch.setattr(
        "app.services.extract.generate_structured",
        lambda **kwargs: response,
    )

    with pytest.raises(ClaimExtractionError):
        extract_claims(text)
