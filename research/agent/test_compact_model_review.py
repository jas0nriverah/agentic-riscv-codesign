from copy import deepcopy
import unittest
from compact_model_review import compact
class CompactTest(unittest.TestCase):
    def fixture(self):return dict(candidate='model_followups',decision='reject',regression_ids=['a'],evidence=[dict(id='a',regression=True,experiment='x',candidate=2,incumbent=1),dict(id='b',regression=False,experiment='x',candidate=1,incumbent=2)])
    def test_preserves_regressions_without_mutation(self):
        x=self.fixture();before=deepcopy(x);r=compact(x)
        self.assertEqual(x,before);self.assertEqual(r['evidence'],[x['evidence'][0]])
        self.assertEqual(r['decision'],'reject');self.assertEqual(r['evidence_compaction']['omitted_nonregression_count'],1)
        r['evidence'][0]['candidate']=99;self.assertEqual(x,before)
    def test_missing_regression_fails(self):
        x=self.fixture();x['regression_ids']=[]
        with self.assertRaises(ValueError):compact(x)
        x=self.fixture();del x['evidence'][0]['regression']
        with self.assertRaises(ValueError):compact(x)
    def test_digest_accounts_for_omitted_values(self):
        x=self.fixture();a=compact(x);x['evidence'][1]['candidate']=0;b=compact(x)
        self.assertNotEqual(a['evidence_compaction']['full_evidence_sha256'],b['evidence_compaction']['full_evidence_sha256'])
