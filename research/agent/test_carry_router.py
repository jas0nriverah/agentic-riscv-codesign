import unittest
from carry_router import route, uses_comparison

class RoutingContract(unittest.TestCase):
    def test_noncomparison_predictions_are_preserved(self):
        forms=['add(xor(in0,in1),addi(in1,211))','add(sltiu(in0,3),in1)']
        self.assertEqual(route(forms,[1.25,2.5],[99,8]),[1.25,8])
        self.assertFalse(uses_comparison('sub(slli(in0,2),in1)'))
        for op in ('slt','slti','sltu','sltiu'):
            self.assertTrue(uses_comparison(f'xor({op}(in0,2),in1)'))
        with self.assertRaises(ValueError): route(forms,[1],[2])

if __name__=='__main__': unittest.main()
