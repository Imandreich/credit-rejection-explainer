"""Risk scoring model.

СЕЙЧАС: MockScorer (USE_MOCKS=true).
ПОТОМ:  gisharks кладёт ml/scoring.py с функцией score(applicant: dict) -> ScoringResult,
        ставим USE_MOCKS=false — pipeline и API не меняются.
"""
from __future__ import annotations

from importlib import import_module
from math import isfinite
from threading import Lock

from ..config import settings
from ..contracts import ScoringError, ScoringResult, ShapFactor

MEDIAN_INCOME = 3000.0


def value_or_default(applicant: dict, field: str) -> float:
    value = applicant.get(field)
    return 0.5 if value is None else value


class MockScorer:
    """Детерминированная заглушка. Повторяет контракт ScoringResult."""

    def __init__(self, forced: str | None = None):
        self.forced = forced

    def score(self, applicant: dict) -> ScoringResult:
        if self.forced == "scoring_down":
            raise ScoringError("model unavailable")
        if self.forced == "approved":
            return ScoringResult("approved", 0.2, [
                ShapFactor("DAYS_EMPLOYED", 0.10, "decreases_risk"),
            ])
        if self.forced == "no_reasons":
            return ScoringResult("declined", 0.8, [
                ShapFactor("DAYS_BIRTH", 0.20, "increases_risk"),
                ShapFactor("CNT_FAM_MEMBERS", 0.10, "increases_risk"),
            ])

        income = applicant["monthly_income"] or MEDIAN_INCOME
        debt = (applicant.get("annuity") or 0.0) / income if income else 1.0
        contribs = {
            "AMT_ANNUITY": round(debt * 0.4, 4),
            "EXT_SOURCE_2": round((0.5 - value_or_default(applicant, "income_score")) * 0.6, 4),
            "EXT_SOURCE_1": round((0.5 - value_or_default(applicant, "credit_score")) * 0.5, 4),
            "EXT_SOURCE_3": round((0.5 - value_or_default(applicant, "client_score")) * 0.4, 4),
            "AMT_CREDIT": round(((applicant.get("credit_amount") or 0.0) / 1_000_000) * 0.2, 4),
            "DAYS_EMPLOYED": round(-min(applicant.get("employment_years") or 0.0, 40) * 0.01, 4),
        }
        prob = max(0.01, min(0.99, 0.5 + sum(contribs.values())))
        decision = "declined" if prob >= 0.5 else "approved"
        shap = [
            ShapFactor(f, abs(v), "increases_risk" if v > 0 else "decreases_risk")
            for f, v in contribs.items() if v != 0
        ]
        shap.sort(key=lambda x: x.shap_value, reverse=True)
        return ScoringResult(decision, round(prob, 4), shap[:5])


class RealScorer:
    """Load the team's scorer once and normalize its result to the API contract."""

    def __init__(self):
        self._score_fn = None
        self._lock = Lock()

    def _load(self):
        with self._lock:
            if self._score_fn is None:
                candidate = import_module("ml.scoring").score
                if not callable(candidate):
                    raise TypeError("ml.scoring.score must be callable")
                self._score_fn = candidate
            return self._score_fn

    def ready(self) -> bool:
        # The lifespan tries to import the adapter; the first request can retry it.
        return self._score_fn is not None

    def score(self, applicant: dict) -> ScoringResult:
        try:
            result = self._load()(applicant)
            if result.decision not in ("approved", "declined"):
                raise ValueError("Invalid scoring decision")
            probability = float(result.probability_default)
            if not 0 <= probability <= 1:
                raise ValueError("Invalid scoring probability")
            factors = []
            for factor in result.shap_top:
                weight = float(factor.shap_value)
                if (not isinstance(factor.feature, str) or not isfinite(weight)
                        or factor.direction not in ("increases_risk", "decreases_risk")):
                    raise ValueError("Invalid SHAP factor")
                if weight:
                    factors.append(ShapFactor(factor.feature, abs(weight), factor.direction))
            factors.sort(key=lambda factor: factor.shap_value, reverse=True)
            return ScoringResult(result.decision, probability, factors[:5])
        except Exception as exc:
            raise ScoringError("scoring adapter failed") from exc


_real = RealScorer()


def warm_up_scorer() -> None:
    if not settings.USE_MOCKS:
        try:
            _real._load()
        except Exception:
            # Keep health and the structured scoring error available.
            pass


def model_loaded() -> bool:
    return settings.USE_MOCKS or _real.ready()


def get_scorer(forced: str | None = None):
    return MockScorer(forced=forced) if settings.USE_MOCKS else _real
