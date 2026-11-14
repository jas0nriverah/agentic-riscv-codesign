from copy import deepcopy
import unittest
from evidence_facts import query
from review_model_followups import review
class FactsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.packet=review()
    def test_three_previous_qa_failures(self):
        r=query(self.packet,'paired-feature-seeds','metrics',panel='commuted-add-boundary',group='pooled',metric='cap64_false_accept')
        self.assertEqual([e['candidate'] for e in r['records']],[2,2,2])
        self.assertEqual(len({e['seed'] for e in r['records']}),3)
        self.assertFalse(query(self.packet,'seed-ensemble-audit','gate')['passes_recorded_nonregression_checks'])
        self.assertFalse(query(self.packet,'mapped-decomposition-trial','scope')['independent_validation_established'])
    def test_no_fallback_or_partial_gate(self):
        for exp,kind,args in [('invented','metrics',{}),('addition-bit-trial','metrics',{'metric':'invented'}),('addition-bit-trial','gate',{'panel':'lz4-validation'}),('paired-feature-seeds','gate',{})]:
            with self.assertRaises(ValueError):query(self.packet,exp,kind,**args)
    def test_reject_compact_and_tampered_gate(self):
        p=deepcopy(self.packet);p['evidence_compaction']={}
        with self.assertRaises(ValueError):query(p,'addition-bit-trial','gate')
        p=deepcopy(self.packet);p['experiments']['addition-bit-trial']['regression_count']=0
        with self.assertRaises(ValueError):query(p,'addition-bit-trial','gate')
