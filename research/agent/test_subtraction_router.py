import unittest
from subtraction_router import route,uses_subtraction

class Router(unittest.TestCase):
    def test_routes_nested_subtraction_only(self):
        forms=['add(in0,in1)','add(slli(sub(in0,in1),2),in1)','sub(in0,srai(in1,3))']
        self.assertEqual(route(forms,[1,2,3],[10,20,30]),[1,20,30])
        self.assertFalse(uses_subtraction('addi(in0,-1)'))
    def test_rejects_mismatched_arrays(self):
        with self.assertRaises(ValueError):route(['sub(in0,in1)'],[],[1])

if __name__=='__main__':unittest.main()
