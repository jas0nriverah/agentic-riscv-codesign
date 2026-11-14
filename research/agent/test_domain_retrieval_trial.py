import json
from pathlib import Path
import unittest
from addition_bit_features import features
HERE=Path(__file__).resolve().parent
class DomainTest(unittest.TestCase):
    def test_pool_and_scale(self):
        a=json.loads((HERE/'retrieved-residual-trial/outcome.json').read_text());b=json.loads((HERE/'domain-retrieval-trial/outcome.json').read_text())
        self.assertEqual(a['scale'],b['scale']);self.assertEqual(len(b['training_formulas']),32)
        self.assertTrue(all(features(f)[0] for f in b['training_formulas']))
        self.assertEqual(b['training_formulas'],[a['training_formulas'][i] for i in b['original_training_indices']])
        for r in b['results'].values():
            for n in r['neighbors'].values():self.assertTrue(all(0<=i<32 for i in n['indices']))
    def test_budget_failure_retained(self):
        b=json.loads((HERE/'domain-retrieval-trial/outcome.json').read_text())
        self.assertEqual(b['results']['commuted-add-boundary']['groups']['pooled']['candidate']['metrics']['cap64_false_accept'],2)
        self.assertFalse(b['passed_gate']);self.assertFalse(b['production_promotion'])
