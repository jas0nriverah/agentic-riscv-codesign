import json
from pathlib import Path
import unittest
HERE=Path(__file__).resolve().parent
class TargetsTest(unittest.TestCase):
    def test_exact_training_identity(self):
        rows=json.loads((HERE/'mapped-training-targets/outcome.json').read_text())['rows']
        expected=json.loads((HERE/'extreme-add-model/outcome.json').read_text())['training_formulas']
        self.assertEqual([r['formula'] for r in rows],expected)
        self.assertEqual(len(set(expected)),112)
        for r in rows:
            self.assertEqual(r['mapped_lut4']+r['packing_increment'],r['packed_cells'])
            self.assertEqual(len(r['features']),8)
    def test_no_validation_labels(self):
        data=json.loads((HERE/'mapped-training-targets/outcome.json').read_text())
        train={r['formula'] for r in data['rows']}
        panels=json.loads((HERE/'residual-resolution/outcome.json').read_text())['results']
        for panel in panels:
            formulas=json.loads((HERE/panel/'packed-freeze.json').read_text())['formulas']
            self.assertFalse(train.intersection(formulas))
        self.assertFalse(train.intersection(json.loads((HERE/'extreme-add-coverage/plan.json').read_text())['reserved_validation']))
