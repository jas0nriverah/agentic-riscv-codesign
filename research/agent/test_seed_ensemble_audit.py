import unittest
from seed_ensemble_audit import average

def row(p):return dict(status='estimate_only' if p is not None else 'requires_measurement',predicted_cells=p,cap=64,estimated_within_budget=None if p is None else p<=64)
class AverageTest(unittest.TestCase):
    def test_average_and_boundary(self):
        a=[[row(60)],[row(68)],[row(64)]]
        r=average(a)[0]
        self.assertEqual(r['predicted_cells'],64)
        self.assertTrue(r['estimated_within_budget'])
        self.assertEqual(a[0][0]['predicted_cells'],60)
    def test_abstention(self):self.assertIsNone(average([[row(None)],[row(None)]])[0]['predicted_cells'])
    def test_invalid_support(self):
        with self.assertRaises(ValueError):average([[row(None)],[row(1)]])
        with self.assertRaises(ValueError):average([[row(1)],[]])
        with self.assertRaises(ValueError):average([[row(float('nan'))]])
