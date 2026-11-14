import math
import unittest
from residual_integer_audit import intervals,ranges

class BudgetIntervals(unittest.TestCase):
    def test_matches_direct_decisions(self):
        for p in [0,0.49,1,1.5,31.99,32,32.01,64,64.5,95.055,2048,2048.2,3000]:
            for y in [0,1,2,32,64,95,2048,3000]:
                result=intervals(p,y)
                for c in range(1,2049):
                    for k,expected in [('false_accept',p<=c<y),('false_reject',y<=c<p)]:
                        span=result[k];actual=span is not None and span[0]<=c<=span[1]
                        self.assertEqual(actual,expected,(p,y,c,k))
    def test_rounding_can_create_false_acceptance(self):
        self.assertIsNone(intervals(80.2,81)['false_accept'])
        self.assertEqual(intervals(80,81)['false_accept'],[80,80])
    def test_contiguous_ranges(self):
        self.assertEqual(ranges([1,2,4,7,8]),[[1,2],[4,4],[7,8]])
    def test_invalid_values(self):
        for p,y in [(math.nan,1),(math.inf,1),(-1,1),(1,-1),(1,1.5)]:
            with self.assertRaises(ValueError):intervals(p,y)

if __name__=='__main__':unittest.main()
