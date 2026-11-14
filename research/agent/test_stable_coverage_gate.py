import json
from pathlib import Path
import unittest
from stable_coverage_gate import stable
HERE=Path(__file__).resolve().parent
class StabilityTest(unittest.TestCase):
    def test_fold_requirements(self):
        self.assertTrue(stable({0:[1,1],1:[2,2],2:[3,3]}))
        self.assertFalse(stable({0:[1,1],1:[2,2],2:[-1,-1]}))
        self.assertFalse(stable({0:[1,1],1:[2,2]}))
        self.assertFalse(stable({0:[1],1:[2,2],2:[3,3]}))
        self.assertFalse(stable({0:[0,0],1:[2,2],2:[3,3]}))
    def test_noop_is_explicit(self):
        x=json.loads((HERE/'stable-coverage-gate/outcome.json').read_text());old=json.loads((HERE/'power-coverage-model/outcome.json').read_text())
        self.assertTrue(x['passed_gate']);self.assertFalse(x['production_promotion'])
        for p,r in x['results'].items():
            self.assertFalse(any(r['selected_expanded']))
            self.assertEqual(r['responses'],old['results'][p]['responses']['reference'])
