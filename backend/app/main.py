from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .adapters.scoring import warm_up_scorer
from .api.applications import router
from .config import settings
from .db import init_db
from .errors import ApiError


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.retry_locks = tuple(asyncio.Lock() for _ in range(64))
    await asyncio.to_thread(warm_up_scorer)
    yield


app = FastAPI(title="Объяснитель отказов — backend", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",")],
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-Session-Id"],
    expose_headers=["Retry-After", "X-Request-Id"],
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request.state.request_id = uuid.uuid4().hex[:8]
    response = await call_next(request)
    response.headers["X-Request-Id"] = request.state.request_id
    return response


def _error_body(request: Request, code: str, message: str,
                retryable: bool, fields: list) -> dict:
    return {"error": {"code": code, "message": message, "retryable": retryable,
                      "request_id": getattr(request.state, "request_id", ""),
                      "fields": fields}}


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    resp = JSONResponse(status_code=exc.status,
                        content=_error_body(request, exc.code, exc.message, exc.retryable, exc.fields))
    if exc.retry_after is not None:
        resp.headers["Retry-After"] = str(exc.retry_after)
    return resp


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    fields = []
    for err in exc.errors():
        loc = [str(p) for p in err["loc"] if p != "body"]
        fields.append({"field": loc[-1] if loc else "body", "message": "Проверьте значение поля."})
    return JSONResponse(status_code=422, content=_error_body(
        request, "VALIDATION_ERROR", "Не удалось обработать заявку. Проверьте данные.", False, fields))


@app.exception_handler(Exception)
async def generic_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content=_error_body(
        request, "INTERNAL_ERROR", "Не удалось обработать заявку. Попробуйте позже.", True, []))


app.include_router(router)


@app.get("/")
def root():
    return {"service": "refusal-explainer-backend", "docs": "/docs"}
