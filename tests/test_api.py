
from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.services.pipeline import PipelineError


client = TestClient(app)


class FakeAnalysisResult:
    """Mock pipeline result for API testing."""

    def model_dump(self, mode="python"):
        return {
            "evaluation_date": "2026-12-11",
            "claims": [],
            "volatility_results": [],
            "retrieval_results": [],
            "source_assessments": [],
            "verification_results": [],
            "explanations": [],
            "document_summary": {
                "total_claims": 0,
                "fresh_count": 0,
                "stale_count": 0,
                "unverifiable_count": 0,
                "evidence_coverage": 0.0,
                "freshness_among_decided": None,
                "unverifiable_rate": 0.0,
                "overall_status": "no_claims",
                "evaluation_date": "",
                "claim_verdicts": {},
            },
        }


def test_health_endpoint():

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["application"] == "FreshCheck"


def test_analyze_rejects_short_text():

    response = client.post(
        "/analyze",
        json={"text": "Too short"},
    )

    assert response.status_code == 422


def test_analyze_rejects_extra_fields():

    response = client.post(
        "/analyze",
        json={
            "text": "This is a sufficiently long sample text.",
            "unknown_field": "not allowed",
        },
    )

    assert response.status_code == 422


def test_analyze_rejects_invalid_date():

    response = client.post(
        "/analyze",
        json={
            "text": "This is a sufficiently long sample text.",
            "evaluation_date": "not-a-date",
        },
    )

    assert response.status_code == 422


def test_analyze_returns_successful_pipeline_result(monkeypatch):

    captured = {}

    def mock_analyze_text(text, evaluation_date=None):
        captured["text"] = text
        captured["evaluation_date"] = evaluation_date
        return FakeAnalysisResult()

    monkeypatch.setattr(
        "app.main.analyze_text",
        mock_analyze_text,
    )

    response = client.post(
        "/analyze",
        json={
            "text": "This is a sufficiently long sample text.",
            "evaluation_date": "2026-12-11",
        },
    )

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "completed"
    assert body["message"] == (
        "FreshCheck analysis completed successfully."
    )
    assert body["job_id"]

    assert body["result"]["evaluation_date"] == "2026-12-11"
    assert body["result"]["document_summary"]["overall_status"] == "no_claims"

    assert captured["text"] == "This is a sufficiently long sample text."
    assert captured["evaluation_date"] == date(2026, 12, 11)


def test_analyze_uses_default_evaluation_date(monkeypatch):

    captured = {}

    def mock_analyze_text(text, evaluation_date=None):
        captured["evaluation_date"] = evaluation_date
        return FakeAnalysisResult()

    monkeypatch.setattr(
        "app.main.analyze_text",
        mock_analyze_text,
    )

    response = client.post(
        "/analyze",
        json={
            "text": "This is a sufficiently long sample text.",
        },
    )

    assert response.status_code == 200
    assert captured["evaluation_date"] is None


def test_analyze_reports_pipeline_error(monkeypatch):

    def mock_analyze_text(text, evaluation_date=None):
        raise PipelineError(
            "claim_extraction",
            "Test extraction failure.",
        )

    monkeypatch.setattr(
        "app.main.analyze_text",
        mock_analyze_text,
    )

    response = client.post(
        "/analyze",
        json={
            "text": "This is a sufficiently long sample text.",
        },
    )

    assert response.status_code == 502

    body = response.json()

    assert body["detail"]["stage"] == "claim_extraction"
    assert body["detail"]["message"] == "Test extraction failure."
