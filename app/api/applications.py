from __future__ import annotations

import uuid

from fastapi import APIRouter, Request

from ..config import settings
from ..contracts import AllowedFactor, ShapFactor
from ..db import get_record, loads, update_explanation
from ..errors import ApiError
from ..pipeline import build_explanation, explain_stage, run_pipeline
from ..policy import NO_REASONS_TEXT
from ..ratelimit import limiter
from ..schemas import (ApplicationRequest, ApplicationResponse, Explanation,
                       HealthResponse)

router = APIRouter(prefix="/api/v1")


def _session(request: Request) -> str:
    return request.headers.get("X-Session-Id") or str(uuid.uuid4())


def _scenario(request: Request) -> str | None:
    return request.headers.get("X-Debug-Scenario") if settings.DEBUG else None


def _rate_limit(request: Request, session_id: str) -> None:
    ip = request.client.host if request.client else "unknown"
    for key in (f"session:{session_id}", f"ip:{ip}"):
        retry = limiter.check(key)
        if retry is not None:
            raise ApiError(429, "RATE_LIMITED", "Слишком много попыток, попробуйте позже.",
                           True, retry_after=retry)


@router.post("/applications", response_model=ApplicationResponse)
async def create_application(body: ApplicationRequest, request: Request):
    session_id = _session(request)
    _rate_limit(request, session_id)
    return await run_pipeline(body.applicant.model_dump(), session_id, _scenario(request))


@router.get("/applications/{application_id}", response_model=ApplicationResponse)
async def get_application(application_id: str):
    rec = get_record(application_id)
    if rec is None or rec["decision"] is None:
        raise ApiError(404, "NOT_FOUND", "Заявка не найдена.", False)
    mode = rec["explanation_mode"] or "unavailable"
    factors = [AllowedFactor(**a) for a in (loads(rec["allowed_factors_json"]) or [])]
    return ApplicationResponse(
        application_id=application_id, decision=rec["decision"],
        explanation=build_explanation(mode, rec["explanation_text"], factors),
    )


@router.post("/applications/{application_id}/explanation/retry", response_model=Explanation)
async def retry_explanation(application_id: str, request: Request):
    session_id = _session(request)
    _rate_limit(request, session_id)
    rec = get_record(application_id)
    if rec is None:
        raise ApiError(404, "NOT_FOUND", "Заявка не найдена.", False)
    factors = [AllowedFactor(**a) for a in (loads(rec["allowed_factors_json"]) or [])]
    shap_top = [ShapFactor(**s) for s in (loads(rec["shap_top_json"]) or [])]
    if not factors:
        return Explanation(mode="no_reasons", text=NO_REASONS_TEXT)
    stage = await explain_stage(factors, shap_top, None)   # скоринг НЕ пересчитываем
    update_explanation(application_id, stage["mode"], stage["text"],
                       stage["consistency"], stage["verdicts"], stage["llm_attempts"])
    return build_explanation(stage["mode"], stage["text"], factors)


@router.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(status="ok", model_loaded=True,
                          gigachat="ok" if settings.USE_MOCKS else "unknown")