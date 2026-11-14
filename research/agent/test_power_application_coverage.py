import unittest
from power_application_coverage import reason
from power_specialist_inference import load_specialist
class ApplicabilityTest(unittest.TestCase):
    def test_reasons(self):
        m=load_specialist()
        for s,expected in [('sub(in0,in1)','outside_addition_syntax'),('add(in0,addi(in1,1260))','unmeasured_constant'),('add(in0,addi(in1,-2147483648))','extrapolation_disabled'),('add(slli(in0,30),addi(in1,-2147483648))','outside_shift_range'),('add(slli(in0,3),addi(in1,-2147483648))','syntactically_eligible')]:self.assertEqual(reason(m,s),expected)
