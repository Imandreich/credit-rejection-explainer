import re
from dataclasses import dataclass
from app.services.policy import AllowedFactor, FORBIDDEN_FOR_EXPLANATION

@dataclass
class ValidationVerdict:
    passed: bool
    violations: list[str]

# Explicit sensitive/internal feature names and unsafe claims are never allowed in user-facing text.
FORBIDDEN_TERMS = {"DAYS_BIRTH", "CNT_FAM_MEMBERS", "CNT_CHILDREN", "CODE_GENDER", "EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3", "SHAP", "вероятность дефолта", "порог модели", "скоринговый балл"}

def validate(text: str, factors: list[AllowedFactor]) -> ValidationVerdict:
    violations=[]; low=text.lower()
    if not text or len(text.strip()) < 12: violations.append("empty_or_too_short")
    if len(text) > 1600: violations.append("too_long")
    for term in FORBIDDEN_TERMS:
        if term.lower() in low: violations.append("forbidden_term")
    # Any numeric detail is disallowed: the LLM must not invent or reveal hidden numeric model data.
    if re.search(r"\d", text): violations.append("numeric_detail")
    allowed_text=" ".join(x.formulation.lower() for x in factors)
    # Conservative semantic proxy: require lexical overlap with allowed formulations.
    tokens={x for x in re.findall(r"[а-яё]{4,}", low)}
    allowed_tokens={x for x in re.findall(r"[а-яё]{4,}", allowed_text)}
    if factors and not (tokens & allowed_tokens): violations.append("unsupported_content")
    return ValidationVerdict(not violations, sorted(set(violations)))

@dataclass
class AuditResult:
    consistency: float

def audit(text: str, shap_top, factors=None) -> AuditResult:
    # Compare only user-visible explanations against the allowlisted formulations
    # associated with the actual SHAP top-5. No score/probability is exposed.
    from app.services.policy import POLICY
    if not shap_top: return AuditResult(0.0)
    actual = [POLICY[x.feature] for x in shap_top if x.feature in POLICY and x.shap_value > 0 and x.direction == "increases_risk" and x.feature not in FORBIDDEN_FOR_EXPLANATION]
    if not actual: return AuditResult(0.0)
    if factors is not None:
        actual = [x for x in actual if any(f.code == x.code for f in factors)]
    if not actual: return AuditResult(0.0)
    low = text.lower()
    confirmed = sum(1 for item in actual if item.formulation.lower() in low)
    return AuditResult(confirmed / len(actual))
