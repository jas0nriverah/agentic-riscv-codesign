import unittest
from review_comparator import review
from candidate_context import linked_reports
from proposal_context import packet
from review_proposal import CUTOFF

class ComparatorReview(unittest.TestCase):
    def test_transfer_failure_overrides_initial_gain(self):
        r=review();self.assertEqual(r['decision'],'reject_global_replacement')
        failures=[e for e in r['evidence'] if e['regression']]
        self.assertEqual({e['metric'] for e in failures},{'worst_under','template_2_mae','cap64_false_reject'})
        self.assertTrue(all(e['panel']=='comparator-transfer' for e in failures))
        gain=next(e for e in r['evidence'] if e['panel']=='comparator-coverage' and e['metric']=='mae')
        self.assertLess(gain['candidate'],gain['incumbent'])
        self.assertFalse(r['execution_allowed'])
    def test_both_reports_attached(self):
        r=packet('comparator_coverage',CUTOFF)
        self.assertEqual({x['path'] for x in linked_reports(r)['reports']},{'research/agent/comparator-coverage/README.md','research/agent/comparator-transfer/README.md'})
        self.assertIn('false rejection',r['task'])
    def test_remaining_errors_not_hidden(self):
        r=review()
        errors={(e['panel'],e['metric']):e['count'] for e in r['remaining_budget_errors']}
        self.assertEqual(errors[('comparator-transfer','cap64_false_accept')],1)
        self.assertEqual(errors[('comparator-transfer','cap64_false_reject')],1)
        self.assertEqual(errors[('comparator-coverage','cap64_false_reject')],2)

if __name__=='__main__':unittest.main()
