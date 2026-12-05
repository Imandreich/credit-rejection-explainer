import uuid
from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.schemas import ApplicationRequest
from app.db import get_db
from app.pipeline import pipeline
from app.services.rate_limit import rate_limiter
from app.errors import ScoringUnavailable, ScoringTimeout
from app.config import settings

router=APIRouter(prefix="/api/v1",tags=["applications"])

def error(status,code,message,retryable,request_id,fields=None):
    return JSONResponse(status_code=status,content={"error":{"code":code,"message":message,"retryable":retryable,"request_id":request_id,"fields":fields or []}})

@router.post("/applications")
async def create_application(payload: ApplicationRequest, request: Request, response: Response, db: Session=Depends(get_db), x_session_id: str=Header(...,alias="X-Session-Id"), x_debug_scenario: str|None=Header(default=None,alias="X-Debug-Scenario")):
    request_id="req_"+uuid.uuid4().hex[:12]
    if not 8<=len(x_session_id)<=128:
        return error(422,"VALIDATION_ERROR","Некорректный идентификатор сессии.",False,request_id,[{"field":"X-Session-Id","message":"Ожидается идентификатор длиной от 8 до 128 символов"}])
    ip=request.client.host if request.client else "unknown"
    allowed,wait=rate_limiter.check(x_session_id,ip)
    if not allowed:
        response.headers["Retry-After"]=str(wait)
        return error(429,"RATE_LIMITED","Слишком много попыток. Попробуйте позже.",True,request_id)
    scenario = x_debug_scenario if settings.debug and x_debug_scenario in {"approved", "declined", "no_reasons", "police_reject", "llm_down", "scoring_down"} else None
    try:
        app_id,decision,explanation=await pipeline.run(payload.model_input(),x_session_id,ip,db,scenario)
        return {"application_id":app_id,"decision":decision,"explanation":explanation}
    except ScoringTimeout:
        return error(504,"PIPELINE_TIMEOUT","Не удалось обработать заявку. Попробуйте позже.",True,request_id)
    except ScoringUnavailable:
        return error(503,"SCORING_UNAVAILABLE","Не удалось обработать заявку. Попробуйте позже.",True,request_id)

@router.post("/applications/{application_id}/explanation/retry")
async def retry_explanation(application_id: str, db: Session=Depends(get_db)):
    result=await pipeline.retry_explanation(application_id,db)
    if result is None: return error(404,"APPLICATION_NOT_FOUND","Заявка не найдена.",False,"req_"+uuid.uuid4().hex[:12])
    return result
