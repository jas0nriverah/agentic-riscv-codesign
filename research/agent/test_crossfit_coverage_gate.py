import json
from pathlib import Path
import unittest
import joblib
HERE=Path(__file__).resolve().parent
class GateTest(unittest.TestCase):
    def test_training_and_complexity(self):
        o=json.loads((HERE/'crossfit-coverage-gate/outcome.json').read_text());tree=joblib.load(HERE/'crossfit-coverage-gate/gate.joblib');self.assertEqual(len(o['training_indices']),48);self.assertLessEqual(tree.get_depth(),2);self.assertEqual(tree.min_samples_leaf,8)
        source=json.loads((HERE/'coverage-crossfit/outcome.json').read_text())['rows']
        self.assertTrue(all(source[i]['addition_domain'] and source[i]['within_original_fold_bounds'] for i in o['training_indices']))
    def test_budget_and_selection(self):
        o=json.loads((HERE/'crossfit-coverage-gate/outcome.json').read_text());prior=json.loads((HERE/'power-coverage-model/outcome.json').read_text())
        for p,r in o['results'].items():
            for i,yes in enumerate(r['selected_expanded']):self.assertEqual(r['responses'][i],prior['results'][p]['responses']['candidate' if yes else 'reference'][i])
            for g in r['groups'].values():
                for k,v in g['reference']['metrics'].items():
                    if k.startswith('cap'):self.assertEqual(v,g['candidate']['metrics'][k])
        self.assertFalse(o['passed_gate']);self.assertFalse(o['production_promotion'])
