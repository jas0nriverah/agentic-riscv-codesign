import json
from pathlib import Path
import unittest
from coverage_crossfit import fold
HERE=Path(__file__).resolve().parent
class CrossfitTest(unittest.TestCase):
    def test_holdout_excluded_from_both_experts(self):
        x=json.loads((HERE/'coverage-crossfit/outcome.json').read_text());seen=[]
        for f,s in x['splits'].items():
            self.assertFalse(set(s['heldout'])&set(s['original_fit']))
            self.assertFalse(set(s['heldout'])&set(s['expanded_fit']))
            self.assertTrue(set(s['original_fit'])<=set(s['expanded_fit']))
            self.assertTrue(all(i<112 for i in s['original_fit']))
            seen.extend(s['heldout'])
        self.assertEqual(sorted(seen),list(range(128)))
        for r in x['rows']:self.assertEqual(fold(r['formula']),r['fold'])
        self.assertLessEqual(x['max_batch_single_difference'],1e-12)
    def test_labels_match_original_training_manifest(self):
        x=json.loads((HERE/'coverage-crossfit/outcome.json').read_text());manifest=json.loads((HERE/'power-coverage-model/outcome.json').read_text())['training_formulas']
        self.assertEqual([r['formula'] for r in x['rows']],manifest)
        self.assertEqual(x['fit_count'],9);self.assertEqual(x['recovery_fits'],0)
