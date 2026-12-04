from typing import Literal, Optional, Union
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Applicant(BaseModel):
    """Canonical v1.0 model contract. Missing model features remain null."""
    model_config = ConfigDict(extra="forbid")
    monthly_income: Optional[float] = Field(default=None, ge=0, le=1e9)
    credit_amount: Optional[float] = Field(default=None, ge=0, le=1e9)
    annuity: Optional[float] = Field(default=None, ge=0, le=1e9)
    age: Optional[int] = Field(default=None, ge=18, le=100)
    employment_years: Optional[float] = Field(default=None, ge=0, le=100)
    credit_score: Optional[float] = Field(default=None, ge=0, le=1)
    income_score: Optional[float] = Field(default=None, ge=0, le=1)
    client_score: Optional[float] = Field(default=None, ge=0, le=1)
    dependents: Optional[int] = Field(default=None, ge=0, le=30)
    children: Optional[int] = Field(default=None, ge=0, le=30)

class LegacyApplicant(BaseModel):
    """Compatibility with the currently supplied short frontend form. Not a substitute for ML features."""
    model_config = ConfigDict(extra="forbid")
    requested_amount: float = Field(ge=0, le=1e9)
    term_months: int = Field(ge=1, le=600)
    monthly_income: float = Field(ge=0, le=1e9)
    monthly_expenses: float = Field(ge=0, le=1e9)
    existing_monthly_payments: float = Field(ge=0, le=1e9)
    credit_card_debt: float = Field(ge=0, le=1e9)
    delinquency_status: Literal["yes", "no", "unknown"]
    max_delinquency_days: Optional[int] = Field(default=None, ge=1, le=3650)
    employment_months: float = Field(ge=0, le=1200)

    @model_validator(mode="after")
    def validate_delay(self):
        if self.delinquency_status == "yes" and self.max_delinquency_days is None:
            raise ValueError("max_delinquency_days обязателен, если были просрочки")
        if self.delinquency_status != "yes" and self.max_delinquency_days is not None:
            raise ValueError("max_delinquency_days должен быть пустым, если просрочек не было или статус неизвестен")
        return self

    def to_model_input(self) -> dict:
        # Only semantically exact mappings are made. Unavailable features stay null.
        return {
            "monthly_income": self.monthly_income,
            "credit_amount": self.requested_amount,
            "annuity": None,
            "age": None,
            "employment_years": self.employment_months / 12.0,
            "credit_score": None, "income_score": None, "client_score": None,
            "dependents": None, "children": None,
        }

class ApplicationRequest(BaseModel):
    applicant: Union[Applicant, LegacyApplicant]

    def model_input(self) -> dict:
        if isinstance(self.applicant, LegacyApplicant):
            return self.applicant.to_model_input()
        return self.applicant.model_dump()

class FactorOut(BaseModel):
    code: str
    label: str

class ExplanationOut(BaseModel):
    mode: Literal["approved", "generated", "template", "no_reasons", "unavailable"]
    text: Optional[str]
    factors: list[FactorOut] = []
    retryable: bool = False

class ApplicationResponse(BaseModel):
    application_id: str
    decision: Literal["approved", "declined"]
    explanation: ExplanationOut

class RetryResponse(BaseModel):
    application_id: str
    decision: Literal["declined"]
    explanation: ExplanationOut

class ErrorFields(BaseModel):
    field: str
    message: str

class ErrorBody(BaseModel):
    code: str
    message: str
    retryable: bool
    request_id: str
    fields: list[ErrorFields] = []

class ErrorResponse(BaseModel):
    error: ErrorBody
