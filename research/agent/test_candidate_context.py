import unittest
from unittest.mock import patch
from candidate_context import linked_reports
from review_arithmetic import review

class CandidateContext(unittest.TestCase):
    def test_real_review_links_both_distinct_scopes(self):
        r=review();c=linked_reports(r)
        self.assertEqual({x['path'] for x in c['reports']},{'research/agent/arithmetic-packed/README.md','research/agent/arithmetic-transfer/README.md'})
        self.assertTrue(all(x['revision']==r['revision'] for x in c['reports']))
        self.assertIn('fails the prespecified subgroup gate',c['reports'][1]['text'])
    def test_missing_report_is_visible_not_fabricated(self):
        with patch('candidate_context.git',return_value=''):
            c=linked_reports(dict(revision='fixed',evidence=[dict(id='A1',source='results/missing/outcome.json')]))
        self.assertEqual(c['reports'],[])
        self.assertEqual(c['missing_reports'],['results/missing/README.md'])
    def test_paths_and_output_are_bounded(self):
        with patch('candidate_context.git',return_value=''):
            with self.assertRaises(ValueError):linked_reports(dict(revision='fixed',evidence=[dict(source='../../secret')]))
        c=linked_reports(review(),limit=1,max_chars=50)
        self.assertEqual(len(c['reports']),1)
        self.assertEqual(len(c['reports'][0]['text']),50)
        self.assertTrue(c['reports'][0]['truncated'])

if __name__=='__main__':unittest.main()
