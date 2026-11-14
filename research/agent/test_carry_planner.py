import json
import unittest
from carry_planner import validate

class ProposalContract(unittest.TestCase):
    def test_citation_and_budget_fail_closed(self):
        packet={'regression_ids':['E18']}
        good=dict(action='comparison_route',evidence_id='E18',max_fits=2,max_new_labels=32,hypothesis='Comparator routing will preserve arithmetic-control predictions.')
        result=validate(json.dumps(good),packet)
        self.assertTrue(result['valid']); self.assertFalse(result['execution_authorized'])
        self.assertFalse(result['hypothesis_semantically_verified'])
        for key,value in [('evidence_id','E1'),('max_fits',3),('max_new_labels',33),('max_fits',True),('action','promote'),('hypothesis','')]:
            with self.subTest(key=key,value=value):
                self.assertFalse(validate(json.dumps(dict(good,**{key:value})),packet)['valid'])
        for response in ('null','[]','not json','{}'):
            self.assertFalse(validate(response,packet)['valid'])

if __name__=='__main__': unittest.main()
