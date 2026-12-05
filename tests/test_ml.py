import unittest
import numpy as np
from catboost import Pool
from ml.model import score, load_model
from ml.predict import EXAMPLES
from ml.features import FEATURES, to_features

class TestML(unittest.TestCase):
    def test_contract(self):
        for a in EXAMPLES:
            r=score(a)
            self.assertTrue(0<=r.probability_default<=1)
            self.assertIn(r.decision,('approved','declined'))
            self.assertLessEqual(len(r.shap_top),5)
            self.assertEqual([abs(f.shap_value) for f in r.shap_top],sorted([abs(f.shap_value) for f in r.shap_top],reverse=True))
            for f in r.shap_top:
                self.assertEqual(f.direction,'increases_risk' if f.shap_value>0 else 'decreases_risk')
    def test_shap_additivity(self):
        m=load_model()
        for a in EXAMPLES:
            x=to_features(a)
            v=m.get_feature_importance(Pool(x),type='ShapValues',thread_count=2)[0]
            self.assertAlmostEqual(float(v.sum()),float(m.predict(x,prediction_type='RawFormulaVal')[0]),places=7)
    def test_invalid(self):
        for a in ({}, {'credit_score':1.2}, {'monthly_income':float('inf')}, {'employment_years':-1}):
            with self.assertRaises(ValueError): score(a)
    def test_new_applicant_and_null(self):
        a=dict(EXAMPLES[0],monthly_income=22000,credit_score=None)
        x=to_features(a)
        self.assertEqual(list(x.columns),FEATURES)
        self.assertEqual(x.iloc[0]['AMT_INCOME_TOTAL'],264000)
        self.assertTrue(np.isnan(x.iloc[0]['EXT_SOURCE_1']))
        self.assertTrue(0<=score(a).probability_default<=1)
    def test_excluded_fields(self):
        a=EXAMPLES[0]
        self.assertEqual(score(a),score(dict(a,age=60,dependents=4,children=3)))
    def test_both_demo_outcomes(self):
        self.assertEqual([score(a).decision for a in EXAMPLES],['approved','declined'])
if __name__=='__main__': unittest.main()
