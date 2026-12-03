from __future__ import annotations

from .contracts import AllowedFactor, ShapFactor

FORBIDDEN_FOR_SCORING: set[str] = set()
FORBIDDEN_FOR_EXPLANATION: set[str] = {
    "DAYS_BIRTH", "CNT_FAM_MEMBERS", "CNT_CHILDREN", "CODE_GENDER",
}

ALLOWED: dict[str, AllowedFactor] = {
    "EXT_SOURCE_2": AllowedFactor(
        "INCOME_SCORE", "Показатель дохода",
        "Показатель дохода повлиял на оценку в сторону повышенного риска",
    ),
    "AMT_ANNUITY": AllowedFactor(
        "ANNUITY", "Ежемесячный платёж",
        "Размер ежемесячного платежа по заявке повысил оценку риска",
    ),
    "AMT_CREDIT": AllowedFactor(
        "CREDIT_AMOUNT", "Сумма кредита",
        "Запрошенная сумма кредита повысила оценку риска",
    ),
    "DAYS_EMPLOYED": AllowedFactor(
        "EMPLOYMENT", "Стаж работы",
        "Указанный стаж работы повысил оценку риска",
    ),
    "EXT_SOURCE_1": AllowedFactor(
        "CREDIT_SCORE", "Кредитный рейтинг",
        "Показатель кредитной истории повысил оценку риска",
    ),
}

NO_REASONS_TEXT = "Учебная модель оценила риск как повышенный. Доступных причин для пояснения нет."
APPROVED_TEXT = "Учебная модель оценила риск как пониженный."


def select_allowed(shap_top: list[ShapFactor]) -> list[AllowedFactor]:
    """Только факторы к отказу и только разрешённые. Пусто = mode no_reasons."""
    out: list[AllowedFactor] = []
    seen: set[str] = set()
    for f in shap_top:
        if f.direction != "increases_risk" or not f.shap_value:
            continue
        if f.feature in FORBIDDEN_FOR_EXPLANATION or f.feature in FORBIDDEN_FOR_SCORING:
            continue
        factor = ALLOWED.get(f.feature)
        if factor and factor.code not in seen:
            seen.add(factor.code)
            out.append(factor)
    return out


def template_text(factors: list[AllowedFactor]) -> str:
    sentences = [f"{factor.formulation}." for factor in factors]
    return " ".join(["Учебная модель оценила риск как повышенный.", *sentences])
