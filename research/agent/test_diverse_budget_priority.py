import unittest
from diverse_budget_priority import symmetry_key,choose
class DiversePriority(unittest.TestCase):
    def test_commutation_and_renaming(self):
        self.assertEqual(symmetry_key('or(in0,sltiu(in1,2))'),symmetry_key('or(sltiu(in0,2),in1)'))
    def test_constants_sharing_and_direction_retained(self):
        self.assertNotEqual(symmetry_key('slli(in0,2)'),symmetry_key('slli(in0,3)'))
        self.assertNotEqual(symmetry_key('add(in0,in0)'),symmetry_key('add(in0,in1)'))
        self.assertNotEqual(symmetry_key('sub(slli(in0,2),in1)'),symmetry_key('sub(in1,slli(in0,2))'))
    def test_diversity_replaces_duplicate_with_next_candidate(self):
        rows=[dict(formula='or(in0,sltiu(in1,2))',prediction=31.9),dict(formula='or(sltiu(in0,2),in1)',prediction=31.9),dict(formula='slli(in0,3)',prediction=65)]
        r=choose(rows,2)
        self.assertEqual(r['selected_count'],2);self.assertEqual(len({x['symmetry_key'] for x in r['selected']}),2)
        self.assertEqual(r,choose(list(reversed(rows)),2))
    def test_underfilled_budget_explicit(self):
        rows=[dict(formula='add(in0,in1)',prediction=64),dict(formula='add(in1,in0)',prediction=64)]
        r=choose(rows,2);self.assertTrue(r['underfilled']);self.assertEqual(r['selected_count'],1)
if __name__=='__main__':unittest.main()
