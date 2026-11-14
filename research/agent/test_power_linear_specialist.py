import unittest
from power_linear_specialist import descriptor,estimate
class SpecialistTest(unittest.TestCase):
    def test_domain_and_extrapolation(self):
        m=dict(constants=[-2147483648,-1073741824],min_shift=2,max_shift=29,intercept=95,slope=-3)
        self.assertTrue(estimate(m,'add(in0,addi(in1,-2147483648))')['extrapolation'])
        self.assertEqual(estimate(m,'add(addi(in0,-2147483648),slli(in1,7))')['prediction'],74)
        self.assertIsNone(estimate(m,'add(addi(in0,-2147483648),slli(in1,30))'))
        self.assertIsNone(estimate(m,'add(in0,addi(in1,1260))'))
        self.assertIsNone(descriptor('add(in0,addi(in0,-2147483648))'))
