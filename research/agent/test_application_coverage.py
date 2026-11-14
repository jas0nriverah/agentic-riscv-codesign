import copy
import json
from pathlib import Path
import unittest
from application_coverage import audit
from candidate_context import linked_reports
from review_shift_expert import review

class Coverage(unittest.TestCase):
    def setUp(self):
        self.report=json.loads((Path(__file__).parent/'heatshrink-transfer/applicability.json').read_text())
    def test_real_negative_coverage_is_attached(self):
        result=review()
        self.assertEqual(result['application_evidence']['heatshrink']['eligible_pool_count'],0)
        self.assertIn('research/agent/heatshrink-transfer/README.md', [r['path'] for r in linked_reports(result)['reports']])
        self.assertFalse(result['execution_allowed'])
    def test_forged_eligibility_rejected(self):
        self.report['pool'][0]['eligible']=True
        with self.assertRaises(ValueError):audit(self.report)
    def test_inflated_count_rejected(self):
        self.report['eligible_pool_count']=1
        with self.assertRaises(ValueError):audit(self.report)
    def test_cherry_picked_selection_rejected(self):
        self.report['selected']=self.report['selected'][:-1]
        with self.assertRaises(ValueError):audit(self.report)

if __name__=='__main__':unittest.main()
