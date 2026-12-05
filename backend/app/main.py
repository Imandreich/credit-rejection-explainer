import uuid, logging
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import settings
from app.db import init_db
from app.api.applications import router
from app.adapters.scoring import get_scorer
from app.adapters.explainer import get_explainer

logging.basicConfig(level=logging.INFO)
app=FastAPI(title="Объяснитель отказов — Backend API",version="1.0.0",description="Учебный демонстрационный backend. Не предназначен для реального кредитования.")
app.add_middleware(CORSMiddleware,allow_origins=settings.cors_origin_list,allow_credentials=False,allow_methods=["GET","POST","OPTIONS"],allow_headers=["Content-Type","X-Session-Id","X-Debug-Scenario"] )
app.include_router(router)

@app.on_event("startup")
def startup(): init_db()

@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    fields=[]
    for err in exc.errors():
        loc=[str(x) for x in err.get("loc",[]) if x not in ("body",)]
        fields.append({"field":".".join(loc),"message":"Проверьте значение поля."})
    return JSONResponse(status_code=422,content={"error":{"code":"VALIDATION_ERROR","message":"Поля заявки не прошли проверку.","retryable":False,"request_id":"req_"+uuid.uuid4().hex[:12],"fields":fields}})

@app.exception_handler(Exception)
async def internal_handler(request: Request, exc: Exception):
    logging.exception("Unhandled backend error",exc_info=exc)
    return JSONResponse(status_code=500,content={"error":{"code":"INTERNAL_ERROR","message":"Не удалось обработать заявку. Попробуйте позже.","retryable":True,"request_id":"req_"+uuid.uuid4().hex[:12],"fields":[]}})

@app.get("/api/v1/health")
def health():
    model_mode=settings.scorer_mode
    try:
        get_scorer()
        if model_mode.lower() == "real":
            from ml.model import load_model
            from ml.features import FEATURES
            from app.services.policy import FORBIDDEN_FOR_SCORING
            if set(FEATURES) & FORBIDDEN_FOR_SCORING:
                raise ValueError("Model contains excluded features")
            load_model()
        model_loaded=True
    except Exception:
        model_loaded=False
    try: get_explainer(); llm="unknown" if settings.gigachat_mode=="real" else "ok"
    except Exception: llm="down"
    return {"status":"ok","model_loaded":model_loaded,"model_mode":model_mode,"gigachat":llm}
