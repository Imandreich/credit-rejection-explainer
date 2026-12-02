from fastapi.testclient import TestClient

from app.config import settings

settings.DEBUG = True
settings.EVAL_MODE = True
settings.AUDIT_DB_PATH = "test_audit.db"

from app.main import app  # noqa: E402

client = TestClient(app)

APPLICANT = {
    "monthly_income": 45000, "credit_amount": 900000, "annuity": 26500,
    "age": 34, "employment_years": 5, "credit_score": 0.45,
    "income_score": 0.62, "client_score": 0.38, "dependents": 2, "children": 1,
}


def post(scenario=None, body=None):
    headers = {"X-Session-Id": "test-session"}
    if scenario:
        headers["X-Debug-Scenario"] = scenario
    return client.post("/api/v1/applications",
                       json=body or {"applicant": APPLICANT}, headers=headers)


def test_health():
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_declined():
    r = post()
    assert r.status_code == 200
    assert r.json()["decision"] == "declined"
    assert r.json()["explanation"]["mode"] in ("generated", "template")


def test_approved():
    r = post("approved")
    assert r.json()["decision"] == "approved"
    assert r.json()["explanation"]["mode"] == "approved"


def test_no_reasons():
    assert post("no_reasons").json()["explanation"]["mode"] == "no_reasons"


def test_llm_down():
    r = post("llm_down")
    assert r.status_code == 200
    assert r.json()["explanation"]["mode"] == "unavailable"
    assert r.json()["explanation"]["retryable"] is True


def test_police_reject():
    assert post("police_reject").json()["explanation"]["mode"] == "template"


def test_scoring_down():
    r = post("scoring_down")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "SCORING_UNAVAILABLE"


def test_validation():
    r = post(body={"applicant": dict(APPLICANT, age=10)})
    assert r.status_code == 422
    assert r.json()["error"]["fields"][0]["field"] == "age"


def test_get_and_retry():
    aid = post("llm_down").json()["application_id"]
    assert client.get(f"/api/v1/applications/{aid}").status_code == 200
    r = client.post(f"/api/v1/applications/{aid}/explanation/retry",
                    headers={"X-Session-Id": "test-session"})
    assert r.status_code == 200
    assert r.json()["mode"] in ("generated", "template")