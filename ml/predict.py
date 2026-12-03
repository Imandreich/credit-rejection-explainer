"""Локальная демонстрация на фиксированных вымышленных анкетах."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal
import pandas as pd
from catboost import CatBoostClassifier,Pool
from ml.train import FEATURES
EXAMPLES=[dict(monthly_income=18000,credit_amount=500000,annuity=3000,employment_years=10),dict(monthly_income=6000,credit_amount=500000,annuity=4500,employment_years=1)]
@dataclass
class ShapFactor:
    feature:str
    shap_value:float
    direction:Literal['increases_risk','decreases_risk']
@dataclass
class ScoringResult:
    decision:Literal['approved','declined']
    probability_default:float
    shap_top:list[ShapFactor]
@lru_cache(maxsize=1)
def load_model():
    m=CatBoostClassifier(); m.load_model(str(Path(__file__).parent/'artifacts'/'model.cbm')); return m
def score(applicant:dict)->ScoringResult:
    # Только фиксированные демонстрационные анкеты, не реальные клиенты.
    if applicant not in EXAMPLES: raise ValueError('Используйте одну из синтетических анкет EXAMPLES')
    x=pd.DataFrame([[applicant['monthly_income']*12,applicant['credit_amount'],applicant['annuity']*12,-applicant['employment_years']*365.25]],columns=FEATURES)
    m=load_model(); p=float(m.predict_proba(x)[0,1]); v=m.get_feature_importance(Pool(x),type='ShapValues')[0]
    factors=[ShapFactor(n,float(s),'increases_risk' if s>0 else 'decreases_risk') for n,s in zip(FEATURES,v[:-1]) if s!=0]
    factors.sort(key=lambda f:abs(f.shap_value),reverse=True)
    return ScoringResult('declined' if p>=.1 else 'approved',p,factors[:5])
