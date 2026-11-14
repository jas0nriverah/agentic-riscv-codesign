import unittest
from review_model_followups import review
from proposal_context import packet
from review_proposal import CUTOFF
class ReviewTest(unittest.TestCase):
    def test_recomputed_failures(self):
        r=review()
        self.assertEqual(r['decision'],'reject_tested_followups')
        self.assertFalse(r['execution_allowed'])
        self.assertTrue(all(x['regression_count']>0 for x in r['experiments'].values()))
        self.assertEqual(len(r['paired_boundary']),3)
        for x in r['paired_boundary']:
            self.assertEqual((x['counts'],x['zeros'],x['bits']),(0,0,2))
        self.assertEqual(r['regression_ids'],[e['id'] for e in r['evidence'] if e['regression']])
    def test_packet(self):
        r=packet('model_followups',CUTOFF)
        self.assertTrue(r['revision'].startswith('cdb35054'))
        self.assertIn('paired-seed',r['task'])
