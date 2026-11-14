import copy
import json
import unittest
from selective_planner_trial import evaluate,HERE

class PlannerTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p=json.loads((HERE/'selective-planner-trial/protocol.json').read_text())
    def evaluate(self,p,arm='controller_scaffold'):
        return evaluate(json.dumps(p),arm,self.p['template'],self.p['review'])
    def test_controller_preserves_evidence(self):
        d=dict(action='change_router',hypothesis='Test subgroup-specific error routing.',intervention='Freeze and evaluate on fresh circuits.')
        r=self.evaluate(d)
        self.assertTrue(r['valid']);self.assertFalse(r['execution_authorized'])
        self.assertFalse(r['hypothesis_verified'])
        self.assertEqual(r['proposal']['observations'],self.p['template']['observations'])
        self.assertEqual(r['proposal']['coverage'],self.p['review']['coverage'])
    def test_generator_cannot_override_budget(self):
        self.assertEqual(self.evaluate(dict(action='change_router',hypothesis='x',intervention='y',budget={}))['errors'],['decision_schema'])
    def test_abstention_zeros_compute(self):
        r=self.evaluate(dict(action='abstain',hypothesis='Insufficient evidence.',intervention='Wait for review.'))
        self.assertTrue(r['valid']);self.assertFalse(any(r['proposal']['budget'].values()))
    def test_bad_outputs_rejected(self):
        for p in (None,[],{'action':'change_router'},dict(action='execute',hypothesis='x',intervention='y')):
            self.assertFalse(self.evaluate(p)['valid'])
        self.assertFalse(evaluate('```json\n{}\n```','full_contract',self.p['template'],self.p['review'])['valid'])
    def test_full_contract_must_preserve_denominator(self):
        p=copy.deepcopy(self.p['template']);p.update(action='change_router',hypothesis='x',intervention='y')
        p['observations'][0]['denominator']=16
        self.assertIn('unsupported_observation',self.evaluate(p,'full_contract')['errors'])

if __name__=='__main__':unittest.main()
