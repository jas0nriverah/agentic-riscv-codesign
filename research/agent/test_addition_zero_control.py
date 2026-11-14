import json
from pathlib import Path
import unittest
import joblib
import numpy as np
HERE=Path(__file__).resolve().parent
class ZeroControlTest(unittest.TestCase):
    def test_no_tree_uses_zero_columns(self):
        m=joblib.load(HERE/'addition-zero-control/models.joblib')
        self.assertEqual(m['residual'].n_features_in_,13)
        self.assertTrue(all(np.all(t.tree_.feature<8) for t in m['residual'].estimators_))
    def test_base_and_hyperparameters_preserved(self):
        a=joblib.load(HERE/'residual-resolution/models.joblib');b=joblib.load(HERE/'addition-zero-control/models.joblib')
        self.assertEqual(a['residual'].get_params(),b['residual'].get_params())
        np.testing.assert_array_equal(a['positive'][-1].coef_,b['positive'][-1].coef_)
        np.testing.assert_array_equal(a['low'],b['low']);np.testing.assert_array_equal(a['high'],b['high'])
    def test_support_and_budget_counts(self):
        r=json.loads((HERE/'addition-zero-control/outcome.json').read_text())
        self.assertFalse(r['passed_gate']);self.assertFalse(r['production_promotion'])
        for panel in r['results'].values():
            a,b=panel['responses']['reference'],panel['responses']['candidate']
            self.assertEqual([v['status'] for v in a],[v['status'] for v in b])
            for group in panel['comparisons'].values():
                for k,v in group['reference']['metrics'].items():
                    if k.startswith('cap'):self.assertEqual(v,group['candidate']['metrics'][k])
