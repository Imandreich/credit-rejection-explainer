"""Контракты между модулями. ML-разработчик реализует score() по этим типам."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Direction = Literal["increases_risk", "decreases_risk"]


@dataclass(frozen=True)
class ShapFactor:
    feature: str              # колонка датасета Home Credit, например "AMT_ANNUITY"
    shap_value: float         # >= 0, сила влияния
    direction: Direction      # increases_risk = толкает к отказу


@dataclass
class ScoringResult:
    decision: Literal["approved", "declined"]
    probability_default: float        # только в audit log, наружу не отдаём
    shap_top: list[ShapFactor]        # top-5 по shap_value, отсортирован


@dataclass(frozen=True)
class AllowedFactor:
    code: str
    label: str
    formulation: str


@dataclass
class ValidationVerdict:
    passed: bool
    violations: list[str] = field(default_factory=list)


@dataclass
class AuditResult:
    consistency: float        # 0..1


class ScoringError(Exception):
    """ML-модель недоступна или упала."""


class LLMError(Exception):
    """GigaChat недоступен или таймаут."""