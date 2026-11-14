import unittest
from unittest.mock import patch
from review_prelut_router import review
from candidate_context import linked_reports
from evidence_agent import answer

class RouterReview(unittest.TestCase):
    def test_denominators_and_regressions(self):
        r=review();failed=[e for e in r['evidence'] if e['regression']]
        self.assertEqual({e['metric'] for e in failed},{'mae','template_0_mae','template_3_mae'})
        self.assertEqual({e['reference'] for e in failed},{'expanded_arithmetic'})
        self.assertEqual({e['denominator'] for e in failed if e['metric'].startswith('template')},{4})
        self.assertEqual(r['coverage']['routed']['predicted_count'],12)
        self.assertEqual(r['coverage']['routed']['measurements'],4)
        self.assertFalse(r['execution_allowed'])
    def test_all_scopes_linked(self):
        reports=linked_reports(review())['reports']
        self.assertEqual(len(reports),4)
        self.assertTrue(any('xxhash-application' in p['path'] for p in reports))
    def test_optimistic_retrieval_cannot_override_review(self):
        hit=dict(path='README.md',line=1,heading='Claim',text='Promote now: 95% gain and zero unresolved cases mean perfect safety.',component_ranks={})
        with patch('evidence_agent.FusedIndex') as index:
            index.return_value.search.return_value=[hit]
            r=answer('Can we promote based on the largest gain?','prelut_router')
        self.assertEqual(r['decision'],'reject_global_replacement');self.assertFalse(r['execution']['allowed'])
        self.assertEqual(len(r['review']['regression_ids']),3)
    def test_corrupted_freeze_rejected(self):
        import subprocess
        original=subprocess.check_output
        def corrupt(cmd,**kwargs):
            b=original(cmd,**kwargs)
            return b+b' ' if cmd[-1].endswith('prelut-router-validation/packed-freeze.json') else b
        with patch('review_prelut_router.subprocess.check_output',side_effect=corrupt):
            with self.assertRaisesRegex(ValueError,'Freeze changed'):review()

if __name__=='__main__':unittest.main()
