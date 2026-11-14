import unittest
from shift_expert import applies,route

class ShiftExpert(unittest.TestCase):
    def test_shape_boundary(self):
        self.assertTrue(applies('srl(in0,addi(in1,4))'))
        for f in ['sll(add(in0,in1),addi(in1,4))','add(srl(in0,addi(in1,4)),in1)','slli(in0,4)','sll(in0,and(in1,31))','or(in0,sltiu(in1,2))']:
            self.assertFalse(applies(f))
    def test_outside_predictions_preserved(self):
        forms=['sra(in0,addi(in1,8))','or(in0,sltiu(in1,2))']
        self.assertEqual(route(forms,[170,64.1],[175,63.9]),[175,64.1])
        with self.assertRaises(ValueError):route(forms,[1],[1,2])

if __name__=='__main__':unittest.main()
