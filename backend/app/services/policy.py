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
# В текущем архиве файл без расширения. Нет файла/валидного списка — нет раскрытия.
_POLICY_PATH = Path(__file__).resolve().parents[2] / "policy" / "allowed_factors"
try:
    _config = yaml.safe_load(_POLICY_PATH.read_text(encoding="utf-8")) or {}
    FORBIDDEN_FOR_SCORING = set(_config.get("forbidden_for_scoring", []))
    FORBIDDEN_FOR_EXPLANATION = set(_config.get("forbidden_for_explanation", [])) | {"DAYS_BIRTH", "CNT_FAM_MEMBERS", "CNT_CHILDREN", "CODE_GENDER"}
    POLICY = {x["feature"]: AllowedFactor(x["code"], x["label"], x["formulation"]) for x in _config.get("allowed", [])}
except Exception:
    FORBIDDEN_FOR_SCORING = {"DAYS_BIRTH", "CNT_FAM_MEMBERS", "CNT_CHILDREN", "CODE_GENDER"}
    FORBIDDEN_FOR_EXPLANATION = {"DAYS_BIRTH", "CNT_FAM_MEMBERS", "CNT_CHILDREN", "CODE_GENDER"}
    POLICY = {}

def select_allowed(shap_top: list[ShapFactor]) -> list[AllowedFactor]:
    selected=[]; seen=set()
    for item in sorted(shap_top, key=lambda x: abs(x.shap_value), reverse=True)[:5]:
        if item.feature in FORBIDDEN_FOR_EXPLANATION or item.shap_value <= 0 or item.direction != "increases_risk": continue
        if item.feature in POLICY and POLICY[item.feature].code not in seen:
            selected.append(POLICY[item.feature]); seen.add(POLICY[item.feature].code)
    return selected

def template_text(factors: list[AllowedFactor]) -> str:
    if not factors: return "По результатам рассмотрения заявки выявлены факторы, которые не могут быть подробно раскрыты."
    return "Факторы, повысившие оценку риска модели: " + "; ".join(x.formulation[0].lower()+x.formulation[1:] for x in factors) + "."
