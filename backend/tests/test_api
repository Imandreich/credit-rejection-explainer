import os
os.environ["DATABASE_URL"]="sqlite:///./test_audit.db"
os.environ["SCORER_MODE"]="mock"
os.environ["GIGACHAT_MODE"]="mock"
from fastapi.testclient import TestClient
from app.main import app
from app.db import Base, engine
Base.metadata.drop_all(bind=engine); Base.metadata.create_all(bind=engine)
client=TestClient(app)

def test_health():
    r=client.get("/api/v1/health"); assert r.status_code==200 and r.json()["status"]=="ok"

def test_legacy_form_returns_contract():
    payload={"applicant":{"requested_amount":120000,"term_months":24,"monthly_income":80000,"monthly_expenses":25000,"existing_monthly_payments":5000,"credit_card_debt":0,"delinquency_status":"no","max_delinquency_days":None,"employment_months":24}}
    r=client.post("/api/v1/applications",json=payload,headers={"X-Session-Id":"test-session-001"})
    assert r.status_code==200, r.text
    body=r.json(); assert body["decision"] in ("approved","declined")
    assert body["explanation"]["mode"] in ("approved","generated","template","no_reasons","unavailable")
    assert "probability_default" not in body and "shap" not in body

def test_canonical_form():
    payload={"applicant":{"monthly_income":80000,"credit_amount":120000,"annuity":8000,"age":30,"employment_years":2,"credit_score":None,"income_score":None,"client_score":None,"dependents":None,"children":None}}
    r=client.post("/api/v1/applications",json=payload,headers={"X-Session-Id":"test-session-002"})
    assert r.status_code==200, r.text

def test_invalid_form():
    r=client.post("/api/v1/applications",json={"applicant":{"monthly_income":-1}},headers={"X-Session-Id":"test-session-003"})
    assert r.status_code==422 and r.json()["error"]["code"]=="VALIDATION_ERROR"


def test_debug_unavailable_saves_decision_and_retry_route_exists():
    payload={"applicant":{"monthly_income":50000,"credit_amount":700000,"annuity":70000,"age":30,"employment_years":2,"credit_score":None,"income_score":None,"client_score":None,"dependents":None,"children":None}}
    r=client.post("/api/v1/applications",json=payload,headers={"X-Session-Id":"test-session-004","X-Debug-Scenario":"llm_down"})
    assert r.status_code==200 and r.json()["decision"]=="declined"
    assert r.json()["explanation"]["mode"]=="unavailable"
    app_id=r.json()["application_id"]
    retry=client.post(f"/api/v1/applications/{app_id}/explanation/retry",json={})
    assert retry.status_code==200
