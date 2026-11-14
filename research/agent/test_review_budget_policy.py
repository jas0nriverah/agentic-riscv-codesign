import unittest
from review_budget_policy import review
from proposal_context import packet
from review_proposal import CUTOFF
class ReviewTest(unittest.TestCase):
    def test_recomputed_tradeoff(self):
        r=review();e={x['metric']:x for x in r['evidence']}
        self.assertEqual((e['false_accept']['incumbent'],e['false_accept']['candidate']),(5,0))
        self.assertEqual((e['unresolved']['incumbent'],e['unresolved']['candidate']),(96,158))
        self.assertEqual(e['false_reject']['candidate'],11)
        self.assertEqual(e['accept']['denominator'],816)
        self.assertFalse(r['calibrated_safety'])
        self.assertFalse(r['model_accuracy_improved'])
        self.assertFalse(r['execution_allowed'])
    def test_packet_routes_pinned_review(self):
        r=packet('budget_policy',CUTOFF)
        self.assertEqual(r['decision'],'requires_independent_validation')
        self.assertTrue(r['revision'].startswith('fb024f9a'))
        self.assertIn('unresolved',r['task'])
