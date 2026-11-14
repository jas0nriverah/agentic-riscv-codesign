import unittest
from reverse_sub_bit_model import features,predict_one
class BitModel(unittest.TestCase):
    def test_unsigned_representation_equivalence(self):
        self.assertEqual(features('sub(addi(0,-16),in0)'),features('sub(addi(0,4294967280),in0)'))
        self.assertEqual(features('sub(addi(0,31),in0)')[-1],5)
    def test_exception_and_outside_scope_preserve_fallback(self):
        for form in ['sub(addi(0,-1),in0)','sub(addi(0,4294967295),in0)','sub(in0,in1)','sub(addi(0,7),slli(in0,2))','addi(or(in0,in1),1)']:
            self.assertIsNone(features(form));self.assertEqual(predict_one(form,{'coefficients':[0]*5},64.06),64.06)
    def test_orientation_not_silently_swapped(self):
        self.assertIsNone(features('sub(in0,addi(0,-16))'))
if __name__=='__main__':unittest.main()
