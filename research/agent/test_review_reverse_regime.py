import json
import unittest
from unittest.mock import patch
from review_reverse_regime import review
from proposal_context import packet
from review_proposal import CUTOFF
from candidate_context import linked_reports

class ReverseReview(unittest.TestCase):
    def test_all_six_regressions_preserved(self):
        r=review()
        self.assertEqual({(e['reference'],e['metric']) for e in r['evidence'] if e['regression']},
            {('coverage','worst_over'),('coverage','template_3_mae'),('prior_expert','mae'),
             ('prior_expert','worst_under'),('prior_expert','template_1_mae'),('prior_expert','cap32_false_accept')})
        self.assertEqual(r['decision'],'reject_global_replacement')
        self.assertFalse(r['execution_allowed'])

    def test_source_mutation_fails_closed(self):
        import subprocess
        original=subprocess.check_output
        def corrupt(cmd, **kwargs):
            data=original(cmd, **kwargs)
            if cmd[-1].endswith('reverse-regime-validation/expert.py'):
                return data+b'\n# altered\n'
            return data
        with patch('review_reverse_regime.subprocess.check_output',side_effect=corrupt):
            with self.assertRaisesRegex(ValueError,'implementation changed'):review()

    def test_candidate_report_and_task(self):
        r=packet('reverse_regime',CUTOFF)
        self.assertIn('both',r['task'])
        self.assertEqual([x['path'] for x in linked_reports(r)['reports']],
                         ['research/agent/reverse-regime-validation/README.md'])

if __name__=='__main__':unittest.main()
