import json
from pathlib import Path
import unittest
import joblib
import numpy as np
HERE=Path(__file__).resolve().parent
class CoverageModelTest(unittest.TestCase):
    def test_frozen_base_and_support(self):
        a=joblib.load(HERE/'residual-resolution/models.joblib');b=joblib.load(HERE/'power-coverage-model/models.joblib')
        self.assertEqual(a['residual'].get_params(),b['residual'].get_params())
        for key in ('low','high'):np.testing.assert_array_equal(a[key],b[key])
        np.testing.assert_array_equal(a['positive'][-1].coef_,b['positive'][-1].coef_)
        self.assertEqual(a['positive'][-1].intercept_,b['positive'][-1].intercept_)
    def test_training_and_budget_checks(self):
        o=json.loads((HERE/'power-coverage-model/outcome.json').read_text());self.assertEqual(len(set(o['training_formulas'])),128)
        self.assertFalse(o['passed_gate']);self.assertFalse(o['production_promotion'])
        for panel,r in o['results'].items():
            forms=json.loads((HERE/panel/'packed-freeze.json').read_text())['formulas']
            self.assertFalse(set(forms)&set(o['training_formulas']))
            self.assertEqual([x['status'] for x in r['responses']['reference']],[x['status'] for x in r['responses']['candidate']])
            for g in r['comparisons'].values():
                for k,v in g['reference']['metrics'].items():
                    if k.startswith('cap'):self.assertEqual(v,g['candidate']['metrics'][k])
