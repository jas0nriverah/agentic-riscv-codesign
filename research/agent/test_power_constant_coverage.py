import json
from pathlib import Path
import unittest
from shift_coverage import normalized
HERE=Path(__file__).resolve().parent
class CoverageTest(unittest.TestCase):
    def test_unique_training_and_reserved_exclusion(self):
        p=json.loads((HERE/'power-constant-coverage/plan.json').read_text())
        self.assertEqual(p['role'],'training_only');self.assertEqual(len(set(map(normalized,p['test']))),16)
        previous=json.loads((HERE/'extreme-add-model/outcome.json').read_text())['training_formulas']
        reserved=json.loads((HERE/'extreme-add-coverage/plan.json').read_text())['reserved_validation']
        self.assertFalse(set(map(normalized,p['test']))&set(map(normalized,previous+reserved)))
    def test_completed_measurement(self):
        a=json.loads((HERE/'power-constant-coverage/audit.json').read_text())
        self.assertTrue(a['archives_and_models_verified']);self.assertEqual(a['rtl_checks'],5696)
        self.assertFalse(a['production_promotion'])
