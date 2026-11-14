import unittest
from retrieved_residual_trial import retrieve
class RetrievalTest(unittest.TestCase):
    def test_exact_matches_all_averaged(self):
        p,r=retrieve([[1],[1],[1],[1]],[2,4,6,8],[1],[1],k=3)
        self.assertEqual(p,5);self.assertEqual(len(r['indices']),4)
    def test_inverse_distance(self):
        p,r=retrieve([[0],[3]],[0,3],[1],[1])
        self.assertAlmostEqual(p,1);self.assertAlmostEqual(sum(r['weights']),1)
    def test_target_does_not_change_neighbors(self):
        a=retrieve([[0],[3]],[0,3],[1],[1])[1]
        b=retrieve([[0],[3]],[500,-500],[1],[1])[1]
        self.assertEqual(a,b)
    def test_invalid(self):
        with self.assertRaises(ValueError):retrieve([[0]],[1],[0],[0])
        with self.assertRaises(ValueError):retrieve([[0]],[1],[0],[1],k=True)
