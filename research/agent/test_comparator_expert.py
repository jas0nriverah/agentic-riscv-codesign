import unittest
from comparator_expert import applies,route

class ComparatorExpert(unittest.TestCase):
    def test_shape_boundaries(self):
        self.assertTrue(applies('or(addi(in0,7),sltiu(sltiu(addi(in1,42),3),1))'))
        self.assertTrue(applies('xor(sltiu(sltiu(addi(in0,42),7),1),addi(in1,13))'))
        for f in ['xor(in0,sltiu(sltiu(addi(in1,42),7),1))','or(addi(in0,7),sltiu(in1,3))','and(addi(in0,7),sltiu(sltiu(addi(in1,42),3),1))','or(addi(in0,7),sltiu(sltiu(xori(in1,42),3),1))']:
            self.assertFalse(applies(f))
    def test_preserve_outside(self):
        forms=['or(addi(in0,7),sltiu(sltiu(addi(in1,42),3),1))','xor(in0,sltiu(sltiu(addi(in1,42),7),1))']
        self.assertEqual(route(forms,[80,63.9],[90,64.2]),[90,63.9])
        with self.assertRaises(ValueError):route(forms,[1],[1,2])

if __name__=='__main__':unittest.main()
