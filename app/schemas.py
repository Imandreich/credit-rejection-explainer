from typing import Literal, Optional

from pydantic import BaseModel, Field


class Applicant(BaseModel):
    monthly_income: Optional[float] = Field(None, ge=0)   # null можно — ML обработает сам
    credit_amount: float = Field(..., ge=0)
    annuity: float = Field(..., ge=0)
    age: int = Field(..., ge=18, le=100)
    employment_years: float = Field(..., ge=0)
    credit_score: Optional[float] = Field(None, ge=0, le=1)
    income_score: Optional[float] = Field(None, ge=0, le=1)
    client_score: Optional[float] = Field(None, ge=0, le=1)
    dependents: int = Field(..., ge=0)
    children: int = Field(..., ge=0)


class ApplicationRequest(BaseModel):
    applicant: Applicant


class FactorOut(BaseModel):
    code: str
    label: str


class Explanation(BaseModel):
    mode: Literal["approved", "generated", "template", "no_reasons", "unavailable"]
    text: Optional[str] = None
    factors: list[FactorOut] = []
    retryable: bool = False


class ApplicationResponse(BaseModel):
    application_id: str
    decision: Literal["approved", "declined"]
    explanation: Explanation


class HealthResponse(BaseModel):
    status: str
    model_loaded: bool
    gigachat: Literal["ok", "down", "unknown"]