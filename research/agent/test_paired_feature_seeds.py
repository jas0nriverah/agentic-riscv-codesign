import json
from pathlib import Path
import unittest
import joblib
HERE=Path(__file__).resolve().parent
class PairedTest(unittest.TestCase):
    def test_fit_matrix(self):
        models=joblib.load(HERE/'paired-feature-seeds/models.joblib')
        plan=json.loads((HERE/'paired-feature-seeds/plan.json').read_text())
        self.assertEqual(len(models),9)
        for seed in plan['seeds']:
            for arm in plan['arms']:
                m=models[f'{seed}/{arm}']
                self.assertEqual(m.random_state,seed)
                self.assertEqual(m.n_estimators,64)
                self.assertEqual(m.n_jobs,1)
                self.assertEqual(m.n_features_in_,8 if arm=='counts' else 13)
    def test_support_and_nonpromotion(self):
        x=json.loads((HERE/'paired-feature-seeds/outcome.json').read_text())
        self.assertFalse(x['production_promotion'])
        for arms in x['results'].values():
            for panel,r in arms['counts'].items():
                for arm in ('zeros','bits'):
                    self.assertEqual(r['overall']['indices'],arms[arm][panel]['overall']['indices'])
    def test_reported_boundary_failure(self):
        x=json.loads((HERE/'paired-feature-seeds/outcome.json').read_text())
        r=x['summary']['commuted-add-boundary']
        self.assertEqual(r['bits']['cap64_false_accept'],[2,2,2])
        self.assertEqual(r['counts']['cap64_false_accept'],[0,0,0])
