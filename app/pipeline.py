"""Pipeline-оркестратор: порядок шагов из архитектуры."""
from __future__ import annotations

import asyncio
import time
import uuid

from .adapters.explainer import checker, get_explainer, safety
from .adapters.scoring import get_scorer
from .config import settings
from .contracts import AllowedFactor, LLMError, ScoringError, ShapFactor
from .db import dumps, insert_record, now_iso
from .errors import ApiError
from .policy import APPROVED_TEXT, NO_REASONS_TEXT, select_allowed, template_text
from .schemas import ApplicationResponse, Explanation, FactorOut


async def _explain_once(factors, scenario) -> tuple[str, int]:
    """Один вызов LLM с ретраями по GIGACHAT_MAX_RETRIES."""
    explainer = get_explainer()
    retries = 0
    while True:
        try:
            text = await asyncio.wait_for(
                asyncio.to_thread(explainer.explain, factors, scenario),
                timeout=settings.GIGACHAT_TIMEOUT_SEC,
            )
            return text, retries + 1
        except (LLMError, asyncio.TimeoutError) as e:
            if retries < settings.GIGACHAT_MAX_RETRIES:
                retries += 1
                await asyncio.sleep(0.2)
                continue
            raise LLMError(str(e))


async def explain_stage(factors: list[AllowedFactor], shap_top: list[ShapFactor],
                        scenario: str | None = None) -> dict:
    """LLM → Safety Filter (retry до N) → Consistency Checker → mode."""
    deadline = time.monotonic() + settings.LLM_STAGE_DEADLINE_SEC
    regens = 0
    verdicts: list[dict] = []
    llm_attempts, llm_error, consistency = 0, None, None
    mode, text = "template", None

    while True:
        if time.monotonic() > deadline:
            mode = "template"
            break
        try:
            text, llm_attempts = await _explain_once(factors, scenario)
        except LLMError as e:
            llm_error, mode, text = str(e), "unavailable", None
            break
        v = safety.validate(text, factors)
        verdicts.append({"passed": v.passed, "violations": v.violations})
        if v.passed:
            consistency = checker.audit(text, shap_top).consistency
            mode = "generated" if consistency >= settings.CONSISTENCY_THRESHOLD else "template"
            break
        if regens < settings.POLICE_MAX_REGENERATIONS:
            regens += 1
            continue
        mode = "template"
        break

    if mode == "template":
        text = template_text(factors)
    return {"mode": mode, "text": text, "consistency": consistency,
            "verdicts": verdicts, "llm_attempts": llm_attempts, "llm_error": llm_error}


def build_explanation(mode: str, text: str | None, factors: list[AllowedFactor]) -> Explanation:
    fo = [FactorOut(code=f.code, label=f.label) for f in factors] \
        if mode in ("generated", "template") else []
    return Explanation(mode=mode, text=text, factors=fo, retryable=(mode == "unavailable"))


async def run_pipeline(applicant: dict, session_id: str, scenario: str | None) -> ApplicationResponse:
    started = time.monotonic()
    application_id = str(uuid.uuid4())
    rec = {
        "application_id": application_id, "session_id": session_id,
        "created_at": now_iso(), "applicant_json": dumps(applicant),
        "decision": None, "probability_default": None, "shap_top_json": None,
        "allowed_factors_json": None, "explanation_mode": None, "explanation_text": None,
        "llm_attempts": 0, "llm_error": None, "police_verdicts_json": None,
        "consistency": None, "latency_ms": 0,
    }

    def log_and(resp: ApplicationResponse | None = None):
        rec["latency_ms"] = int((time.monotonic() - started) * 1000)
        insert_record(rec)
        return resp

    # 1. Скоринг
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(get_scorer(scenario).score, applicant),
            timeout=settings.SCORING_TIMEOUT_SEC,
        )
    except asyncio.TimeoutError:
        rec["explanation_mode"] = "error_timeout"
        log_and()
        raise ApiError(504, "PIPELINE_TIMEOUT", "Не удалось обработать заявку. Попробуйте позже.", True)
    except ScoringError as e:
        rec["explanation_mode"] = "error_scoring"
        rec["llm_error"] = str(e)
        log_and()
        raise ApiError(503, "SCORING_UNAVAILABLE", "Сервис временно недоступен. Попробуйте позже.", True)

    rec["decision"] = result.decision
    rec["probability_default"] = result.probability_default
    rec["shap_top_json"] = dumps([
        {"feature": f.feature, "shap_value": f.shap_value, "direction": f.direction}
        for f in result.shap_top
    ])

    # 2. Одобрено — без LLM
    if result.decision == "approved":
        rec["explanation_mode"], rec["explanation_text"] = "approved", APPROVED_TEXT
        return log_and(ApplicationResponse(
            application_id=application_id, decision="approved",
            explanation=Explanation(mode="approved", text=APPROVED_TEXT),
        ))

    # 3. Policy
    factors = select_allowed(result.shap_top)
    rec["allowed_factors_json"] = dumps([
        {"code": f.code, "label": f.label, "formulation": f.formulation} for f in factors
    ])
    if not factors:
        rec["explanation_mode"], rec["explanation_text"] = "no_reasons", NO_REASONS_TEXT
        return log_and(ApplicationResponse(
            application_id=application_id, decision="declined",
            explanation=Explanation(mode="no_reasons", text=NO_REASONS_TEXT),
        ))

    # 4. Объяснение + проверки
    stage = await explain_stage(factors, result.shap_top, scenario)
    rec.update({
        "explanation_mode": stage["mode"], "explanation_text": stage["text"],
        "consistency": stage["consistency"],
        "police_verdicts_json": dumps(stage["verdicts"]),
        "llm_attempts": stage["llm_attempts"], "llm_error": stage["llm_error"],
    })
    return log_and(ApplicationResponse(
        application_id=application_id, decision="declined",
        explanation=build_explanation(stage["mode"], stage["text"], factors),
    ))