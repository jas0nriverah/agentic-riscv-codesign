import unittest
from application_training_coverage import shape,normalized_shape
class Coverage(unittest.TestCase):
    def test_constants_masked_but_structure_preserved(self):
        self.assertEqual(shape('slli(add(in0,in1),2)'),shape('slli(add(in0,in1),16)'))
        self.assertNotEqual(shape('slli(add(in0,in1),2)'),shape('add(slli(in0,2),in1)'))
    def test_commutative_and_global_input_renaming(self):
        self.assertEqual(normalized_shape('or(sltiu(in0,1),in1)'),normalized_shape('or(in0,sltiu(in1,3))'))
    def test_sharing_and_direction_not_erased(self):
        self.assertNotEqual(normalized_shape('add(in0,in0)'),normalized_shape('add(in0,in1)'))
        self.assertNotEqual(normalized_shape('sub(slli(in0,2),in1)'),normalized_shape('sub(in1,slli(in0,2))'))
if __name__=='__main__':unittest.main()
