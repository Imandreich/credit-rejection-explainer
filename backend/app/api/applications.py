from __future__ import annotations

import asyncio
import hashlib
import re
import secrets
import uuid

from fastapi import APIRouter, Request

from ..adapters.explainer import get_explainer, mock
from ..adapters.scoring import model_loaded
from ..config import settings
from ..contracts import AllowedFactor, ShapFactor
from ..db import get_record, loads, update_explanation
from ..errors import ApiError
from ..pipeline import build_explanation, explain_stage, run_pipeline
from ..ratelimit import limiter
from ..schemas import ApplicationRequest, ApplicationResponse, Explanation, HealthResponse

router = APIRouter(prefix="/api/v1")
SESSION_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,128}")


def _session(request: Request, *, required: bool = False) -> str:
    value = request.headers.get("X-Session-Id")
    if not value and not required:
        value = str(uuid.uuid4())
    if not value or not SESSION_PATTERN.fullmatch(value):
        raise ApiError(422, "VALIDATION_ERROR", "Проверьте идентификатор сессии.")
    return value


def _owned_record(application_id: str, session_id: str) -> dict:
    record = get_record(application_id)
    stored = (record or {}).get("session_id") or ""
    digest = hashlib.sha256(session_id.encode()).hexdigest()
    if (
        not record or record["decision"] is None
        or not (
            secrets.compare_digest(stored.encode(), f"sha256:{digest}".encode())
            or secrets.compare_digest(stored.encode(), session_id.encode())
        )
    ):
        raise ApiError(404, "NOT_FOUND", "Разбор не найден.")
    return record


def _scenario(request: Request) -> str | None:
    if settings.DEBUG and settings.USE_MOCKS:
        return request.headers.get("X-Debug-Scenario")
    return None


def _rate_limit(request: Request, session_id: str) -> None:
    ip = request.client.host if request.client else "unknown"
    retry = limiter.check(f"ip:{ip}", f"session:{session_id}")
    if retry is not None:
        raise ApiError(429, "RATE_LIMITED", "Слишком много попыток, попробуйте позже.",
                       True, retry_after=retry)


def _saved_explanation(record: dict, factors: list[AllowedFactor]) -> Explanation:
    return build_explanation(record["explanation_mode"], record["explanation_text"], factors)


@router.post("/applications", response_model=ApplicationResponse)
async def create_application(body: ApplicationRequest, request: Request):
    session_id = _session(request)
    _rate_limit(request, session_id)
    return await run_pipeline(body.applicant.model_dump(), session_id, _scenario(request))


@router.get("/applications/{application_id}", response_model=ApplicationResponse)
async def get_application(application_id: uuid.UUID, request: Request):
    key = str(application_id)
    session_id = _session(request, required=True)
    _rate_limit(request, session_id)
    record = _owned_record(key, session_id)
    factors = [AllowedFactor(**item) for item in (loads(record["allowed_factors_json"]) or [])]
    return ApplicationResponse(
        application_id=key, decision=record["decision"],
        explanation=_saved_explanation(record, factors),
    )


@router.post("/applications/{application_id}/explanation/retry", response_model=Explanation)
async def retry_explanation(application_id: uuid.UUID, request: Request):
    key = str(application_id)
    session_id = _session(request, required=True)
    _rate_limit(request, session_id)
    lock = request.app.state.retry_locks[application_id.int % len(request.app.state.retry_locks)]
    try:
        await asyncio.wait_for(lock.acquire(), timeout=2)
    except asyncio.TimeoutError:
        raise ApiError(503, "EXPLANATION_BUSY", "Объяснение уже обрабатывается. Повторите позже.", True)
    try:
        record = _owned_record(key, session_id)
        factors = [AllowedFactor(**item) for item in (loads(record["allowed_factors_json"]) or [])]
        if record["explanation_mode"] != "unavailable":
            return _saved_explanation(record, factors)

        shap_top = [ShapFactor(**item) for item in (loads(record["shap_top_json"]) or [])]
        stage = await explain_stage(factors, shap_top, _scenario(request))
        if update_explanation(key, stage):
            return build_explanation(stage["mode"], stage["text"], factors)
        return _saved_explanation(_owned_record(key, session_id), factors)
    finally:
        lock.release()


@router.get("/health", response_model=HealthResponse)
async def health():
    loaded = model_loaded()
    explainer = get_explainer()
    if explainer is mock:
        gigachat_status = "ok"
    else:
        gigachat_status = "unknown" if settings.GIGACHAT_CREDENTIALS.get_secret_value() else "down"
    return HealthResponse(status="ok" if loaded else "degraded", model_loaded=loaded,
                          gigachat=gigachat_status)
