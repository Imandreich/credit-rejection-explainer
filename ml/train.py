"""Исследовательское обучение CatBoost."""
import sys,json
from pathlib import Path
import pandas as pd
from catboost import CatBoostClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score,average_precision_score,brier_score_loss
from ml.features import FEATURES
ART=Path(__file__).parent/'artifacts'
def train(path):
    df=pd.read_csv(path,usecols=FEATURES+['TARGET']); x=df[FEATURES].copy(); y=df.TARGET
    x['DAYS_EMPLOYED']=x['DAYS_EMPLOYED'].where(x['DAYS_EMPLOYED']<=0)
    a,b,c,d=train_test_split(x,y,test_size=.2,stratify=y,random_state=42)
    m=CatBoostClassifier(iterations=150,depth=5,learning_rate=.1,thread_count=4,random_seed=42,verbose=False,allow_writing_files=False)
    m.fit(a,c); p=m.predict_proba(b)[:,1]
    metrics=dict(features=FEATURES, seed=42, demo_threshold=.1, rows=len(df),positive=int(y.sum()),prevalence=float(y.mean()),test_rows=len(b),roc_auc=roc_auc_score(d,p),average_precision=average_precision_score(d,p),brier=brier_score_loss(d,p),missing=x.isna().sum().to_dict())
    m.save_model(str(ART/'model.cbm')); (ART/'metrics.json').write_text(json.dumps(metrics,indent=2)); print(metrics)
if __name__=='__main__': train(sys.argv[1])
