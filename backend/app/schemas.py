from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class Applicant(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)

    monthly_income: Optional[float] = Field(None, ge=1)   # null можно — ML обработает сам
    credit_amount: float = Field(..., ge=1)
    annuity: float = Field(..., ge=1)
    age: int = Field(..., ge=18, le=100)
    employment_years: float = Field(..., ge=0, le=60, multiple_of=0.5)
    credit_score: Optional[float] = Field(None, ge=0, le=1)
    income_score: Optional[float] = Field(None, ge=0, le=1)
    client_score: Optional[float] = Field(None, ge=0, le=1)
    dependents: int = Field(..., ge=1, le=20)
    children: int = Field(..., ge=0, le=20)


class ApplicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicant: Applicant


class FactorOut(BaseModel):
    code: str
    label: str


class Explanation(BaseModel):
    mode: Literal["approved", "generated", "template", "no_reasons", "unavailable"]
    text: Optional[str] = None
    factors: list[FactorOut] = Field(default_factory=list)
    retryable: bool = False


class ApplicationResponse(BaseModel):
    application_id: str
    decision: Literal["approved", "declined"]
    explanation: Explanation


class HealthResponse(BaseModel):
    status: str
    model_loaded: bool
    gigachat: Literal["ok", "down", "unknown"]
