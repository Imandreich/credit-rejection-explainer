"""Изолированная проверка API с обученным CatBoost и мок-объяснителем."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r'''
from fastapi.testclient import TestClient
from app.main import app
from app.db import SessionLocal, get_record
from app.services.policy import select_allowed
from app.adapters.scoring import ShapFactor
from ml.model import score
from ml.predict import EXAMPLES
import json
from math import isclose

with TestClient(app) as client:
    health = client.get('/api/v1/health')
    assert health.status_code == 200 and health.json()['model_loaded'] and health.json()['model_mode'] == 'real', health.text
    for i, applicant in enumerate([*EXAMPLES, dict(EXAMPLES[0], credit_score=None, monthly_income=22000)]):
        expected = score(applicant)
        response = client.post('/api/v1/applications', json={'applicant': applicant}, headers={'X-Session-Id': f'test-ml-session-{i}'})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body['decision'] == expected.decision, body
        assert set(body) == {'application_id', 'decision', 'explanation'}, body
        assert set(body['explanation']) == {'mode', 'text', 'factors', 'retryable'}, body
        if expected.decision == 'declined':
            assert body['explanation']['mode'] in {'generated', 'template'}, body
        assert 'probability_default' not in response.text and 'shap_value' not in response.text, body
        with SessionLocal() as db:
            record = get_record(db, body['application_id'])
            assert isclose(record.probability_default, expected.probability_default)
            assert json.loads(record.shap_top_json) == [x.__dict__ for x in expected.shap_top]
        print(i, body['decision'], body['explanation']['mode'])
    assert not select_allowed([ShapFactor('AMT_INCOME_TOTAL', -.5, 'decreases_risk')])
    assert not select_allowed([ShapFactor('EXT_SOURCE_1', .5, 'increases_risk')])
    assert select_allowed([ShapFactor('AMT_INCOME_TOTAL', .5, 'increases_risk')])
'''

class TestMLIntegration(unittest.TestCase):
    def test_api_real_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (ROOT, ROOT/'backend'))),
                       APP_ENV='test', SCORER_MODE='real', GIGACHAT_MODE='mock', DEBUG='false',
                       DATABASE_URL='sqlite:///' + (Path(tmp)/'audit.db').as_posix())
            result = subprocess.run([sys.executable, '-c', SCRIPT], cwd=ROOT, env=env,
                                    capture_output=True, text=True, timeout=60, encoding='utf-8', errors='replace')
            self.assertEqual(result.returncode, 0, result.stdout + '\n' + result.stderr)
            print(result.stdout.strip())

if __name__ == '__main__': unittest.main()
