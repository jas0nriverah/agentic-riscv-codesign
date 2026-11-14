import unittest
from unittest.mock import Mock
import numpy as np
from prelut_domain_router import domain,infer_routed

class DomainRouter(unittest.TestCase):
    def test_nested_reverse_subtraction_and_direction(self):
        for f in ['sub(addi(0,31),in0)','or(sub(addi(0,7),srli(in0,5)),in1)','xor(in1,sub(lui(16),xor(in0,in1)))']:
            self.assertEqual(domain(f),'reverse_subtraction')
        for f in ['sub(in0,addi(0,31))','sub(in0,in1)','mul(in0,in1)','addi(lui(16),1)']:
            self.assertEqual(domain(f),'expanded_arithmetic')
    def test_abstention_does_not_switch_experts(self):
        narrow=dict(low=np.zeros(8),high=np.ones(8),positive=Mock(),residual=Mock())
        broad=dict(low=np.zeros(8),high=np.full(8,100),positive=Mock(),residual=Mock())
        r=infer_routed(dict(reverse_subtraction=narrow,expanded_arithmetic=broad),'sub(addi(0,7),in0)',[2]*8,64)
        self.assertEqual(r['status'],'requires_measurement');self.assertEqual(r['expert'],'reverse_subtraction')
        broad['positive'].predict.assert_not_called()
    def test_expanded_estimate_uses_only_selected_expert(self):
        m=dict(low=np.zeros(8),high=np.ones(8),positive=Mock(),residual=Mock());m['positive'].predict.return_value=[50];m['residual'].predict.return_value=[2]
        r=infer_routed(dict(expanded_arithmetic=m),'mul(in0,in1)',[1]*8,64)
        self.assertEqual(r['predicted_cells'],52);self.assertFalse(r['certified'])

if __name__=='__main__':unittest.main()
