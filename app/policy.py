from __future__ import annotations

from .contracts import AllowedFactor, ShapFactor

FORBIDDEN_FOR_SCORING: set[str] = set()
FORBIDDEN_FOR_EXPLANATION: set[str] = {
    "DAYS_BIRTH", "CNT_FAM_MEMBERS", "CNT_CHILDREN", "CODE_GENDER",
}

ALLOWED: dict[str, AllowedFactor] = {
    "EXT_SOURCE_2": AllowedFactor(
        "CREDIT_HISTORY", "Кредитная история",
        "В вашей кредитной истории есть факторы, которые снижают вероятность одобрения",
    ),
    "AMT_ANNUITY": AllowedFactor(
        "DEBT_RATIO", "Долговая нагрузка",
        "Наблюдается высокая нагрузка по существующим кредитам",
    ),
    "AMT_CREDIT": AllowedFactor(
        "CREDIT_AMOUNT", "Сумма кредита",
        "Запрошенная сумма кредита высока относительно ваших параметров",
    ),
    "DAYS_EMPLOYED": AllowedFactor(
        "EMPLOYMENT", "Стаж работы",
        "Текущий стаж работы недостаточен для выбранной суммы",
    ),
    "EXT_SOURCE_1": AllowedFactor(
        "CREDIT_SCORE", "Кредитный рейтинг",
        "Внешний кредитный рейтинг ниже требуемого уровня",
    ),
}

NO_REASONS_TEXT = "К сожалению, мы не можем одобрить вашу заявку в данный момент."
APPROVED_TEXT = "Ваша заявка одобрена"


def select_allowed(shap_top: list[ShapFactor]) -> list[AllowedFactor]:
    """Только факторы к отказу и только разрешённые. Пусто = mode no_reasons."""
    out: list[AllowedFactor] = []
    seen: set[str] = set()
    for f in shap_top:
        if f.direction != "increases_risk":
            continue
        if f.feature in FORBIDDEN_FOR_EXPLANATION or f.feature in FORBIDDEN_FOR_SCORING:
            continue
        factor = ALLOWED.get(f.feature)
        if factor and factor.code not in seen:
            seen.add(factor.code)
            out.append(factor)
    return out


def template_text(factors: list[AllowedFactor]) -> str:
    labels = ", ".join(f.label for f in factors)
    return f"Ваша заявка не соответствует нашим критериям одобрения. Основные факторы: {labels}."