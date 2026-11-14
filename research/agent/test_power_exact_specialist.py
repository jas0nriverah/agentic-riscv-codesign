import unittest
from power_exact_specialist import exact_fit,estimate
class ExactTest(unittest.TestCase):
    def test_exact_relation_and_budget_boundary(self):
        intercept,slope=exact_fit([2,4,7,29],[89,83,74,8]);self.assertEqual((intercept,slope),(95,-3))
        m=dict(intercept=intercept,slope=slope,constants=[-2147483648],min_shift=2,max_shift=29)
        p=estimate(m,'add(in0,addi(in1,-2147483648))')['prediction'];self.assertEqual(type(p),int);self.assertTrue(p<=95)
    def test_fail_closed(self):
        for x,y in [([2,4,7],[89,83,75]),([2,2],[89,88]),([2,4],[89,84]),([2.0,4],[89,83])]:
            with self.assertRaises(ValueError):exact_fit(x,y)
    def test_order_and_duplicates(self):
        self.assertEqual(exact_fit([4,2,2],[83,89,89]),(95,-3))
