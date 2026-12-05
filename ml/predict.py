"""Локальная демонстрация на вымышленных анкетах. Не банковское решение."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal
from catboost import CatBoostClassifier,Pool
from ml.features import FEATURES, to_features
EXAMPLES=[dict(monthly_income=18000,credit_amount=500000,annuity=3000,employment_years=10,age=40,dependents=2,children=0,credit_score=.75,income_score=.75,client_score=.75),dict(monthly_income=6000,credit_amount=500000,annuity=4500,employment_years=1,age=30,dependents=2,children=1,credit_score=.25,income_score=.25,client_score=.25)]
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
    m=CatBoostClassifier(); m.load_model(str(Path(__file__).parent/'artifacts'/'model.cbm'))
    if list(m.feature_names_) != FEATURES or list(m.classes_) != [0,1]:
        raise ValueError('Артефакт модели не соответствует контракту')
    return m
def score(applicant:dict)->ScoringResult:
    x=to_features(applicant)
    m=load_model(); p=float(m.predict_proba(x,thread_count=2)[0,1]); v=m.get_feature_importance(Pool(x),type='ShapValues',thread_count=2)[0]
    factors=[ShapFactor(n,float(s),'increases_risk' if s>0 else 'decreases_risk') for n,s in zip(FEATURES,v[:-1]) if s!=0]
    factors.sort(key=lambda f:abs(f.shap_value),reverse=True)
    return ScoringResult('declined' if p>=.1 else 'approved',p,factors[:5])
