import unittest
from budget_disagreement import decision

class BudgetDisagreement(unittest.TestCase):
    def test_crossing_cap_defers_without_guess(self):
        r=decision(64.075,63.79)
        self.assertEqual(r['status'],'needs_measurement');self.assertIsNone(r['accepted_caps'])
    def test_agreement_retains_possible_shared_error(self):
        r=decision(63,62)
        self.assertTrue(r['accepted_caps'][64])  # Still unsafe if actual area is 65.
    def test_finite_domain_invariant(self):
        for a in (0,31,32,33,63,64,65,127,128,129):
            for b in (0,31,32,33,63,64,65,127,128,129):
                r=decision(a,b)
                if r['status']=='model_agreement':
                    for cap,v in r['accepted_caps'].items():self.assertEqual(v,a<=cap)
    def test_invalid_predictions_fail_closed(self):
        for x in (float('nan'),float('inf'),-1,True):
            with self.assertRaises(ValueError):decision(x,1)

if __name__=='__main__':unittest.main()
