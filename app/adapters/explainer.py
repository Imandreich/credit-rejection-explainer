"""LLM Explainer + Safety Filter + Consistency Checker. Сейчас моки."""
from __future__ import annotations

import re

from ..contracts import (AllowedFactor, AuditResult, LLMError, ShapFactor,
                         ValidationVerdict)
from ..policy import select_allowed

_FORBIDDEN_TOKENS = ("возраст", "иждивен", "детей", "гендер", "пол ")
_DIGITS = re.compile(r"\d")


class MockExplainer:
    def explain(self, factors: list[AllowedFactor], scenario: str | None = None) -> str:
        if scenario == "llm_down":
            raise LLMError("gigachat unavailable")
        if scenario == "police_reject":
            return "Отказ из-за возраст 34 и иждивенцы 2, доход 2800."
        body = ". ".join(f.formulation for f in factors)
        return f"К сожалению, мы не можем одобрить заявку. {body}."


class GigaChatExplainer:
    """Заглушка: сюда MagistrOfKunjut подключит реальный GigaChat."""

    def explain(self, factors: list[AllowedFactor], scenario: str | None = None) -> str:
        raise LLMError("GigaChat ещё не подключён — оставь USE_MOCKS=true")


class SafetyFilter:
    def validate(self, text: str, factors: list[AllowedFactor]) -> ValidationVerdict:
        violations: list[str] = []
        low = text.lower()
        for tok in _FORBIDDEN_TOKENS:
            if tok in low:
                violations.append(f"forbidden_token:{tok.strip()}")
        if _DIGITS.search(text):
            violations.append("raw_numbers")
        return ValidationVerdict(passed=not violations, violations=violations)


class ConsistencyChecker:
    def audit(self, text: str, shap_top: list[ShapFactor]) -> AuditResult:
        allowed = select_allowed(shap_top)
        if not allowed:
            return AuditResult(0.0)
        low = text.lower()
        mentioned = sum(
            1 for f in allowed
            if f.formulation.lower() in low or f.label.lower() in low
        )
        return AuditResult(round(mentioned / len(allowed), 4))


def get_explainer():
    from ..config import settings
    return MockExplainer() if settings.USE_MOCKS else GigaChatExplainer()


safety = SafetyFilter()
checker = ConsistencyChecker()