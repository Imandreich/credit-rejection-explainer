import time

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "USE_MOCKS", True)
    monkeypatch.setattr(settings, "DEBUG", True)
    monkeypatch.setattr(settings, "EVAL_MODE", True)
    monkeypatch.setattr(settings, "AUDIT_DB_PATH", str(tmp_path / "audit.db"))
    with TestClient(app, headers={"X-Session-Id": "test-session"}) as test_client:
        yield test_client

APPLICANT = {
    "monthly_income": 45000, "credit_amount": 900000, "annuity": 26500,
    "age": 34, "employment_years": 5, "credit_score": 0.45,
    "income_score": 0.62, "client_score": 0.38, "dependents": 2, "children": 1,
}


def post(client, scenario=None, body=None):
    headers = {"X-Session-Id": "test-session"}
    if scenario:
        headers["X-Debug-Scenario"] = scenario
    return client.post("/api/v1/applications",
                       json=body or {"applicant": APPLICANT}, headers=headers)


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_declined(client):
    r = post(client)
    assert r.status_code == 200
    assert r.json()["decision"] == "declined"
    assert r.json()["explanation"]["mode"] in ("generated", "template")


def test_approved(client):
    r = post(client, "approved")
    assert r.json()["decision"] == "approved"
    assert r.json()["explanation"]["mode"] == "approved"


def test_no_reasons(client):
    assert post(client, "no_reasons").json()["explanation"]["mode"] == "no_reasons"


def test_llm_down(client):
    r = post(client, "llm_down")
    assert r.status_code == 200
    assert r.json()["explanation"]["mode"] == "unavailable"
    assert r.json()["explanation"]["retryable"] is True


def test_police_reject(client):
    assert post(client, "police_reject").json()["explanation"]["mode"] == "template"


def test_scoring_down(client):
    r = post(client, "scoring_down")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "SCORING_UNAVAILABLE"


def test_validation(client):
    r = post(client, body={"applicant": dict(APPLICANT, age=10)})
    assert r.status_code == 422
    assert r.json()["error"]["fields"][0]["field"] == "age"


def test_get_and_retry(client):
    aid = post(client, "llm_down").json()["application_id"]
    assert client.get(f"/api/v1/applications/{aid}").status_code == 200
    r = client.post(f"/api/v1/applications/{aid}/explanation/retry",
                    headers={"X-Session-Id": "test-session"})
    assert r.status_code == 200
    assert r.json()["mode"] == "generated"
    assert client.post(f"/api/v1/applications/{aid}/explanation/retry").json() == r.json()

def test_other_session_cannot_read_or_retry(client):
    aid = post(client, "llm_down").json()["application_id"]
    path = f"/api/v1/applications/{aid}"
    headers = {"X-Session-Id": "other-session"}
    assert client.get(path, headers=headers).status_code == 404
    assert client.post(f"{path}/explanation/retry", headers=headers).status_code == 404
    assert client.get(path).json()["explanation"]["mode"] == "unavailable"


def test_public_payload_and_audit_do_not_contain_the_questionnaire(client):
    from app.db import get_record

    payload = post(client).json()
    assert set(payload) == {"application_id", "decision", "explanation"}
    assert set(payload["explanation"]) == {"mode", "text", "factors", "retryable"}
    record = get_record(payload["application_id"])
    assert record["applicant_json"] is None
    assert record["session_id"].startswith("sha256:")
    assert "возраст" not in payload["explanation"]["text"].lower()


def test_scoring_timeout_and_deadline(client, monkeypatch):
    from app import pipeline

    original = pipeline.get_scorer

    class SlowScorer:
        def score(self, applicant):
            time.sleep(0.05)
            return original().score(applicant)

    monkeypatch.setattr(pipeline, "get_scorer", lambda scenario: SlowScorer())
    monkeypatch.setattr(settings, "SCORING_TIMEOUT_SEC", 0.005)
    response = post(client)
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "PIPELINE_TIMEOUT"


def test_rate_limit(client, monkeypatch):
    from app import ratelimit

    monkeypatch.setattr(settings, "EVAL_MODE", False)
    monkeypatch.setattr(settings, "RATE_LIMIT_MAX", 1)
    monkeypatch.setattr(ratelimit.limiter, "_hits", {})
    monkeypatch.setattr(ratelimit.limiter, "_purge_after", 0.0)
    assert post(client).status_code == 200
    response = post(client)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
