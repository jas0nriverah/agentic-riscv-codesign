import unittest
from addition_bit_features import features
class FeaturesTest(unittest.TestCase):
    def test_signed_boundary(self):
        self.assertEqual(features('add(addi(in0,-2147483648),slli(in1,1))'),[1,1,31,1,1])
    def test_commutation(self):
        self.assertEqual(features('add(slli(in1,3),addi(in0,-1))'),features('add(addi(in0,-1),slli(in1,3))'))
    def test_modular_constant(self):
        self.assertEqual(features('add(in0,addi(in1,-1))'),features('add(in0,addi(in1,4294967295))'))
        self.assertEqual(features('add(in0,addi(in1,0))'),[1,0,32,0,0])
    def test_domain(self):
        self.assertEqual(features('add(in0,addi(in0,1))'),[0]*5)
        self.assertEqual(features('sub(in0,in1)'),[0]*5)
