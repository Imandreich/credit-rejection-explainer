import unittest
import numpy as np
import pandas as pd
from catboost import Pool
from ml.predict import score,EXAMPLES,load_model
from ml.train import FEATURES
class TestML(unittest.TestCase):
    def test_contract(self):
        for a in EXAMPLES:
            r=score(a)
            self.assertTrue(0<=r.probability_default<=1)
            self.assertIn(r.decision,('approved','declined'))
            self.assertLessEqual(len(r.shap_top),5)
            self.assertEqual([abs(f.shap_value) for f in r.shap_top],sorted([abs(f.shap_value) for f in r.shap_top],reverse=True))
            for f in r.shap_top: self.assertEqual(f.direction,'increases_risk' if f.shap_value>0 else 'decreases_risk')
    def test_shap_additivity(self):
        m=load_model()
        for a in EXAMPLES:
            x=pd.DataFrame([[a['monthly_income']*12,a['credit_amount'],a['annuity']*12,-a['employment_years']*365.25]],columns=FEATURES)
            v=m.get_feature_importance(Pool(x),type='ShapValues')[0]
            self.assertAlmostEqual(float(v.sum()),float(m.predict(x,prediction_type='RawFormulaVal')[0]),places=7)
    def test_demo_only(self):
        with self.assertRaises(ValueError): score({})
if __name__=='__main__': unittest.main()
