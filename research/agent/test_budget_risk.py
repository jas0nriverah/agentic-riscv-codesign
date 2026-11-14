import unittest
from budget_risk import upper_bound

class RiskBounds(unittest.TestCase):
    def test_zero_errors_and_empty_acceptance(self):
        self.assertAlmostEqual(upper_bound(0,16),1-.05**(1/16))
        self.assertEqual(upper_bound(0,0),1)
        self.assertEqual(upper_bound(5,5),1)
        self.assertLessEqual(upper_bound(0,59),.05)
        self.assertGreater(upper_bound(0,58),.05)
    def test_errors_and_multiplicity_widen_bound(self):
        self.assertGreater(upper_bound(1,16),upper_bound(0,16))
        self.assertGreater(upper_bound(0,16,.05/3),upper_bound(0,16))
        for k,n in [(2,1),(-1,16),(False,16)]:
            with self.assertRaises(ValueError): upper_bound(k,n)

if __name__=='__main__': unittest.main()
