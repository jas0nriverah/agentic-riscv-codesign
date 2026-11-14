import unittest
from review_arithmetic import review
from proposal_context import packet
from review_proposal import CUTOFF

class ArithmeticReview(unittest.TestCase):
    def test_gains_do_not_hide_transfer_failure(self):
        r=review()
        self.assertEqual(r['decision'],'reject_global_replacement')
        e={(x['panel'],x['metric']):x for x in r['evidence']}
        self.assertLess(e['arithmetic-packed','mae']['candidate'],e['arithmetic-packed','mae']['incumbent'])
        self.assertTrue(e['arithmetic-transfer','template_0_mae']['regression'])
        self.assertTrue(e['arithmetic-transfer','worst_over']['regression'])
        self.assertFalse(r['execution_allowed'])
    def test_packet_uses_candidate_cutoff(self):
        r=packet('arithmetic_coverage',CUTOFF)
        self.assertEqual(r['candidate'],'arithmetic_coverage')
        self.assertIn('fresh',r['task'])
        self.assertEqual(r['decision'],'reject_global_replacement')

if __name__=='__main__':unittest.main()
