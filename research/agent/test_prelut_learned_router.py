import unittest
from unittest.mock import patch
import numpy as np
from prelut_learned_router import route,score

class Gate:
    def __init__(self,value):self.value=value;self.calls=0
    def predict(self,x):self.calls+=1;return np.array([self.value])

def response(p,expert=None):
    d=dict(status='requires_measurement' if p is None else 'estimate_only',predicted_cells=p,certified=False)
    if expert:d['expert']=expert
    return d

class LearnedRouter(unittest.TestCase):
    def run_route(self,a,b,g,cap=64):
        with patch('prelut_learned_router.infer_routed',return_value=response(a,'reverse_subtraction')),patch('prelut_learned_router.infer',return_value=response(b)):
            return route(g,{'expanded_arithmetic':object()},'in0',[0]*8,cap)
    def test_abstention_preserved(self):
        g=Gate(-1);r=self.run_route(None,30,g)
        self.assertEqual(r['status'],'requires_measurement');self.assertEqual(g.calls,0)
    def test_other_expert_abstention_preserved(self):
        g=Gate(-1);r=self.run_route(30,None,g)
        self.assertEqual(r['predicted_cells'],30);self.assertEqual(g.calls,0)
    def test_each_budget_boundary_blocks_switch(self):
        for c in [32,64,128,50]:
            g=Gate(-1);r=self.run_route(c,c+0.01,g,50)
            self.assertEqual(r['predicted_cells'],c);self.assertEqual(g.calls,0)
    def test_switch_inside_same_budget_bucket(self):
        r=self.run_route(33,34,Gate(-1))
        self.assertEqual(r['expert'],'expanded_arithmetic');self.assertEqual(r['predicted_cells'],34);self.assertFalse(r['certified'])
    def test_tie_keeps_reference(self):
        r=self.run_route(33,34,Gate(0));self.assertEqual(r['expert'],'reverse_subtraction')
    def test_metrics_exclude_abstentions(self):
        r=score([response(None),response(31)],[100,33])
        self.assertEqual(r['predicted'],1);self.assertEqual(r['abstained'],1)
        self.assertEqual(r['metrics']['cap32_false_accept'],1);self.assertEqual(r['metrics']['mae'],2)

if __name__=='__main__':unittest.main()
