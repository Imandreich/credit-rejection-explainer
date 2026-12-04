from dataclasses import dataclass
from pathlib import Path
import yaml
from app.adapters.scoring import ShapFactor

@dataclass
class AllowedFactor:
    code: str
    label: str
    formulation: str

# Two separate lists: scoring exclusions and explanation disclosure exclusions.
_POLICY_PATH = Path(__file__).resolve().parents[2] / "policy" / "allowed_factors.yaml"
_DEFAULT_ALLOWED = [
    {"feature":"AMT_ANNUITY","code":"DEBT_RATIO","label":"Долговая нагрузка","formulation":"Наблюдается высокая нагрузка по платежам по кредиту"},
    {"feature":"AMT_CREDIT","code":"CREDIT_AMOUNT","label":"Параметры кредита","formulation":"Запрашиваемая сумма кредита существенно влияет на оценку заявки"},
    {"feature":"AMT_INCOME_TOTAL","code":"INCOME_STABILITY","label":"Доход","formulation":"Учитывались сведения о подтверждённом доходе"},
    {"feature":"EXT_SOURCE_1","code":"CREDIT_PROFILE","label":"Кредитный профиль","formulation":"Учитывались доступные сведения кредитного профиля"},
    {"feature":"EXT_SOURCE_2","code":"CREDIT_PROFILE","label":"Кредитный профиль","formulation":"Учитывались доступные сведения кредитного профиля"},
    {"feature":"EXT_SOURCE_3","code":"CREDIT_PROFILE","label":"Кредитный профиль","formulation":"Учитывались доступные сведения кредитного профиля"},
    {"feature":"DAYS_EMPLOYED","code":"EMPLOYMENT","label":"Сведения о занятости","formulation":"Учитывались сведения о занятости"},
]
try:
    _config = yaml.safe_load(_POLICY_PATH.read_text(encoding="utf-8")) or {}
except Exception:
    _config = {}
FORBIDDEN_FOR_SCORING = set(_config.get("forbidden_for_scoring", []))
FORBIDDEN_FOR_EXPLANATION = set(_config.get("forbidden_for_explanation", ["DAYS_BIRTH", "CNT_FAM_MEMBERS", "CNT_CHILDREN", "CODE_GENDER"]))
_allowed = _config.get("allowed") or _DEFAULT_ALLOWED
POLICY = {x["feature"]: AllowedFactor(x["code"], x["label"], x["formulation"]) for x in _allowed}

def select_allowed(shap_top: list[ShapFactor]) -> list[AllowedFactor]:
    selected=[]; seen=set()
    for item in sorted(shap_top, key=lambda x: abs(x.shap_value), reverse=True)[:5]:
        if item.feature in FORBIDDEN_FOR_EXPLANATION: continue
        if item.feature in POLICY and POLICY[item.feature].code not in seen:
            selected.append(POLICY[item.feature]); seen.add(POLICY[item.feature].code)
    return selected

def template_text(factors: list[AllowedFactor]) -> str:
    if not factors: return "По результатам рассмотрения заявки выявлены факторы, которые не могут быть подробно раскрыты."
    return "На решение повлияли следующие обстоятельства: " + "; ".join(x.formulation[0].lower()+x.formulation[1:] for x in factors) + "."
