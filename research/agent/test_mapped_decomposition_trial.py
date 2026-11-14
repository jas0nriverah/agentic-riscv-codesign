import json
from pathlib import Path
import unittest
import joblib
from mapped_decomposition_trial import predict
HERE=Path(__file__).resolve().parent
class DecompositionTest(unittest.TestCase):
    def test_saved_inference_uses_only_eight_features(self):
        model=joblib.load(HERE/'mapped-decomposition-trial/models.joblib')
        for name in ('positive','mapped_residual','overhead'):self.assertEqual(model[name].n_features_in_,8)
        out=json.loads((HERE/'mapped-decomposition-trial/outcome.json').read_text())
        prior=json.loads((HERE/'extreme-add-model/outcome.json').read_text())
        for panel,r in out['results'].items():
            for row,v in zip(r['responses']['candidate'],prior['results'][panel]['semantic_features'],strict=True):
                if row['expert']=='mapped_decomposition':self.assertEqual(row['predicted_cells'],float(predict(model,[v])[0]))
    def test_support_and_budgets(self):
        out=json.loads((HERE/'mapped-decomposition-trial/outcome.json').read_text())
        self.assertFalse(out['passed_gate']);self.assertFalse(out['production_promotion'])
        for r in out['results'].values():
            self.assertEqual([x['status'] for x in r['responses']['reference']],[x['status'] for x in r['responses']['candidate']])
            for g in r['groups'].values():
                for k,v in g['reference']['metrics'].items():
                    if k.startswith('cap'):self.assertEqual(v,g['candidate']['metrics'][k])
