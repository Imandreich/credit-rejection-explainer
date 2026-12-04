from dataclasses import dataclass
from typing import Literal
from app.config import settings
from app.errors import ScoringUnavailable

@dataclass
class ShapFactor:
    feature: str
    shap_value: float
    direction: Literal["increases_risk", "decreases_risk"]

@dataclass
class ScoringResult:
    decision: Literal["approved", "declined"]
    probability_default: float
    shap_top: list[ShapFactor]

class MockScorer:
    """Deterministic demo adapter only. It is not a credit model and must not be used for lending."""
    def score(self, applicant: dict) -> ScoringResult:
        income = applicant.get("monthly_income")
        amount = applicant.get("credit_amount")
        annuity = applicant.get("annuity")
        # Synthetic demo signal; if required model inputs are absent, produce an explicitly synthetic result.
        if income is None or amount is None:
            raise ScoringUnavailable("Mock scorer requires monthly_income and credit_amount")
        burden = (annuity / income) if annuity is not None and income else (amount / max(income * 12, 1))
        declined = burden > 1.0
        if annuity is None:
            factor = ShapFactor("AMT_CREDIT", 0.31 if declined else -0.22, "increases_risk" if declined else "decreases_risk")
        else:
            factor = ShapFactor("AMT_ANNUITY", 0.34 if declined else -0.24, "increases_risk" if declined else "decreases_risk")
        second = ShapFactor("AMT_INCOME_TOTAL", 0.18 if income < 50000 else -0.16, "increases_risk" if income < 50000 else "decreases_risk")
        return ScoringResult("declined" if declined else "approved", 0.72 if declined else 0.18, sorted([factor, second], key=lambda x: abs(x.shap_value), reverse=True)[:5])

class ModelScorer:
    """Adapter contract for the team's real ML module. Configure module path when it is delivered."""
    def score(self, applicant: dict) -> ScoringResult:
        try:
            from ml.model import score  # expected team integration contract
            result = score(applicant)
            factors = [ShapFactor(x.feature, float(x.shap_value), x.direction) for x in result.shap_top]
            return ScoringResult(result.decision, float(result.probability_default), factors[:5])
        except Exception as exc:
            raise ScoringUnavailable("Risk scoring model is not available") from exc

def get_scorer():
    if settings.scorer_mode.lower() == "mock": return MockScorer()
    if settings.scorer_mode.lower() == "real": return ModelScorer()
    raise ValueError("SCORER_MODE must be mock or real")
