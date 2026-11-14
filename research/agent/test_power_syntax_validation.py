import json
from pathlib import Path
import unittest
from power_specialist_inference import apply_specialist
HERE=Path(__file__).resolve().parent
class SyntaxTest(unittest.TestCase):
    def test_integration_and_archive_audits(self):
        h=HERE/'power-syntax-validation';f=json.loads((h/'exact-predictions.json').read_text());o=json.loads((h/'outcome.json').read_text());a=json.loads((h/'exact-audit.json').read_text())
        for s,r,y in zip(f['formulas'],f['responses']['reference'],o['packed_labels'],strict=True):self.assertEqual(apply_specialist(r,s)['predicted_cells'],y)
        self.assertTrue(a['passed']);self.assertEqual(a['rtl_checks'],5696)
        self.assertTrue(json.loads((h/'audit.json').read_text())['archives_and_models_verified'])
    def test_variant_balance(self):
        f=json.loads((HERE/'power-syntax-validation/exact-predictions.json').read_text())['formulas']
        self.assertEqual(sum(s.startswith('add(slli(') for s in f),8)
        self.assertEqual(sum(s.startswith('add(addi(in1,') for s in f),8)
        self.assertEqual(len(set(f)),16)
