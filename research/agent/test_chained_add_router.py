import unittest
from unittest.mock import patch
from chained_add_router import covered,infer_targeted

class TargetedAddition(unittest.TestCase):
    def test_supported_patterns(self):
        for f in ['add(in0,addi(in1,7))','add(slli(in0,9),addi(in1,-7))','add(slli(in1,0),addi(in0,7))']:
            self.assertTrue(covered(f))
    def test_unintended_patterns_excluded(self):
        for f in ['mul(in0,addi(in1,7))','add(in0,addi(in0,7))','add(in0,in1)','add(in0,add(in1,in0))','add(slli(in0,32),addi(in1,7))','add(srli(in0,2),addi(in1,7))','add(in0,addi(lui(32),7))']:
            self.assertFalse(covered(f))
    def test_outside_scope_preserves_original_exactly(self):
        expected={'status':'estimate_only','predicted_cells':12}
        with patch('chained_add_router.infer_routed',return_value=expected),patch('chained_add_router.infer') as alternate:
            self.assertIs(infer_targeted({},None,'mul(in0,in1)',[0]*8),expected)
            alternate.assert_not_called()
    def test_covered_abstention_does_not_fallback(self):
        with patch('chained_add_router.infer',return_value={'status':'requires_measurement','predicted_cells':None}),patch('chained_add_router.infer_routed') as old:
            r=infer_targeted({},None,'add(in0,addi(in1,7))',[0]*8)
            self.assertEqual(r['status'],'requires_measurement');old.assert_not_called()

if __name__=='__main__':unittest.main()
