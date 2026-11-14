import unittest
from review_shift_expert import review
from proposal_context import packet
from review_proposal import CUTOFF

class ShiftReview(unittest.TestCase):
    def test_passed_panels_do_not_authorize_promotion(self):
        r=review()
        self.assertEqual(r['regression_ids'],[])
        self.assertEqual(r['decision'],'requires_independent_application_validation')
        self.assertEqual(sum(x['count'] for x in r['remaining_budget_errors']),3)
        self.assertFalse(r['execution_allowed'])
        self.assertEqual(r['application_evidence']['new_application_test'],'no_eligible_computations')
    def test_candidate_packet_keeps_evidence_scope(self):
        r=packet('shift_expert',CUTOFF)
        self.assertEqual(r['candidate'],'shift_expert')
        self.assertIn('unchanged expert',r['task'])
        self.assertIn('not independent',r['application_evidence']['jsmn'])

if __name__=='__main__':unittest.main()
