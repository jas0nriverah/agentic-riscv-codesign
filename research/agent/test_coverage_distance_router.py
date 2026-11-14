import unittest
from coverage_distance_router import choose
class GateTest(unittest.TestCase):
    def test_strict_nearest_and_ties(self):
        self.assertTrue(choose([[0]],[[2]],[1.5],[1])['use_expanded'])
        self.assertFalse(choose([[0]],[[2]],[1],[1])['use_expanded'])
        self.assertFalse(choose([[0]],[[2]],[0],[1])['use_expanded'])
    def test_scale_and_invalid(self):
        self.assertEqual(choose([[0]],[[2]],[1.5],[2])['new_distance'],0.25)
        with self.assertRaises(ValueError):choose([[0]],[[2]],[1],[0])
        with self.assertRaises(ValueError):choose([],[[2]],[1],[1])
