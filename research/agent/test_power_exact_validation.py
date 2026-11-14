import json
from pathlib import Path
import unittest
from power_exact_specialist import estimate
HERE=Path(__file__).resolve().parent
class FreshTest(unittest.TestCase):
    def test_fresh_nontraining_identity(self):
        f=json.loads((HERE/'power-exact-validation/exact-predictions.json').read_text());train=json.loads((HERE/'power-coverage-model/outcome.json').read_text())['training_formulas'];self.assertFalse(set(f['formulas'])&set(train));self.assertEqual(len(set(f['formulas'])),16)
        model=json.loads((HERE/'power-exact-specialist/model.json').read_text())
        self.assertTrue(all(estimate(model,s) is not None and not estimate(model,s)['extrapolation'] for s in f['formulas']))
    def test_exact_labels_and_audits(self):
        f=json.loads((HERE/'power-exact-validation/exact-predictions.json').read_text());o=json.loads((HERE/'power-exact-validation/outcome.json').read_text());a=json.loads((HERE/'power-exact-validation/exact-audit.json').read_text());archive=json.loads((HERE/'power-exact-validation/audit.json').read_text())
        self.assertEqual([r['predicted_cells'] for r in f['responses']['candidate']],o['packed_labels'])
        self.assertEqual(a['rtl_checks'],5696);self.assertTrue(archive['archives_and_models_verified']);self.assertTrue(a['passed']);self.assertFalse(a['production_promotion'])
        self.assertFalse(any(a['worse_integer_caps'].values()))
