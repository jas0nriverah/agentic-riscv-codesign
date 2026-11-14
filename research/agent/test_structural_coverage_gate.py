import json
from pathlib import Path
import unittest
import joblib
from addition_bit_features import features
HERE=Path(__file__).resolve().parent
class StructuralGateTest(unittest.TestCase):
    def test_saved_gate_replay(self):
        gate=joblib.load(HERE/'structural-coverage-gate/gate.joblib');self.assertEqual(gate.n_features_in_,13);self.assertLessEqual(gate.get_depth(),2)
        o=json.loads((HERE/'structural-coverage-gate/outcome.json').read_text());v=json.loads((HERE/'extreme-add-model/outcome.json').read_text())
        for p,r in o['results'].items():
            forms=json.loads((HERE/p/'packed-freeze.json').read_text())['formulas'];vectors=[x+features(f) for x,f in zip(v['results'][p]['semantic_features'],forms,strict=True)]
            self.assertEqual(gate.predict(vectors).tolist(),r['predicted_gains'])
    def test_budget_counts_and_failure_retained(self):
        o=json.loads((HERE/'structural-coverage-gate/outcome.json').read_text());self.assertFalse(o['passed_gate']);self.assertFalse(o['production_promotion'])
        for r in o['results'].values():
            for g in r['groups'].values():
                for k,v in g['reference']['metrics'].items():
                    if k.startswith('cap'):self.assertEqual(v,g['candidate']['metrics'][k])
