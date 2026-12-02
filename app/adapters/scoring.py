"""Risk scoring model.

СЕЙЧАС: MockScorer (USE_MOCKS=true).
ПОТОМ:  gisharks кладёт ml/scoring.py с функцией score(applicant: dict) -> ScoringResult,
        ставим USE_MOCKS=false — pipeline и API не меняются.
"""
from __future__ import annotations

from ..config import settings
from ..contracts import ScoringError, ScoringResult, ShapFactor

MEDIAN_INCOME = 3000.0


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

        income = applicant.get("monthly_income") or MEDIAN_INCOME
        debt = (applicant.get("annuity") or 0.0) / income if income else 1.0
        contribs = {
            "AMT_ANNUITY": round(debt * 0.4, 4),
            "EXT_SOURCE_2": round((0.5 - (applicant.get("income_score") or 0.5)) * 0.6, 4),
            "EXT_SOURCE_1": round((0.5 - (applicant.get("credit_score") or 0.5)) * 0.5, 4),
            "EXT_SOURCE_3": round((0.5 - (applicant.get("client_score") or 0.5)) * 0.4, 4),
            "AMT_CREDIT": round(((applicant.get("credit_amount") or 0.0) / 1_000_000) * 0.2, 4),
            "DAYS_EMPLOYED": round(-min(applicant.get("employment_years") or 0.0, 40) * 0.01, 4),
            "DAYS_BIRTH": round(0.02 if (applicant.get("age") or 30) < 25 else -0.01, 4),
            "CNT_FAM_MEMBERS": round((applicant.get("dependents") or 0) * 0.01, 4),
        }
        prob = max(0.01, min(0.99, 0.5 + sum(contribs.values())))
        decision = "declined" if prob >= 0.5 else "approved"
        shap = [
            ShapFactor(f, abs(v), "increases_risk" if v > 0 else "decreases_risk")
            for f, v in contribs.items()
        ]
        shap.sort(key=lambda x: x.shap_value, reverse=True)
        return ScoringResult(decision, round(prob, 4), shap[:5])


class RealScorer:
    """Обёртка над реальной моделью gisharks."""

    def __init__(self):
        self._score_fn = None

    def _load(self):
        if self._score_fn is None:
            # Когда появится папка ml/ в корне репозитория — раскомментировать:
            # from ml.scoring import score
            # self._score_fn = score
            raise ScoringError("Real ML не подключена: положи ml/scoring.py и раскомментируй импорт")

    def score(self, applicant: dict) -> ScoringResult:
        self._load()
        return self._score_fn(applicant)


_real = RealScorer()


def get_scorer(forced: str | None = None):
    if settings.USE_MOCKS:
        return MockScorer(forced=forced)
    return _real