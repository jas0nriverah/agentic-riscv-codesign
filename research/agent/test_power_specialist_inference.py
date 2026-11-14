from copy import deepcopy
import json
from pathlib import Path
import unittest
from power_specialist_inference import apply_specialist
HERE=Path(__file__).resolve().parent
class IntegrationTest(unittest.TestCase):
    def baseline(self,p=80,cap=86):return dict(status='estimate_only',predicted_cells=p,estimated_within_budget=p<=cap,cap=cap,certified=False)
    def test_real_frozen_validation(self):
        f=json.loads((HERE/'power-exact-validation/exact-predictions.json').read_text())
        for s,a,b in zip(f['formulas'],f['responses']['reference'],f['responses']['candidate'],strict=True):
            got=apply_specialist(a,s);self.assertEqual(got['predicted_cells'],b['predicted_cells']);self.assertEqual(got['estimated_within_budget'],b['estimated_within_budget']);self.assertFalse(got['certified'])
    def test_requested_cap_and_input_immutability(self):
        for cap in (85,86,87):
            r=self.baseline(cap=cap);saved=deepcopy(r);out=apply_specialist(r,'add(addi(in0,-2147483648),slli(in1,3))')
            self.assertEqual(r,saved);self.assertEqual(out['cap'],cap);self.assertEqual(out['estimated_within_budget'],86<=cap)
    def test_extrapolation_default_off(self):
        r=self.baseline();s='add(in0,addi(in1,-2147483648))'
        self.assertEqual(apply_specialist(r,s),r)
        self.assertTrue(apply_specialist(r,s,allow_extrapolation=True)['extrapolation'])
    def test_abstention_and_outside_domain(self):
        r=dict(status='requires_measurement',predicted_cells=None,estimated_within_budget=None,cap=64,certified=False)
        self.assertEqual(apply_specialist(r,'add(in0,addi(in1,-2147483648))',allow_extrapolation=True),r)
        for s in ('add(in0,addi(in1,1260))','add(addi(in0,-2147483648),slli(in1,30))'):
            r=self.baseline();self.assertEqual(apply_specialist(r,s),r)
    def test_invalid_contract(self):
        for r in (self.baseline(cap=True),dict(self.baseline(),estimated_within_budget=False),dict(self.baseline(),predicted_cells=float('nan'))):
            with self.assertRaises(ValueError):apply_specialist(r,'add(in0,addi(in1,-2147483648))')
