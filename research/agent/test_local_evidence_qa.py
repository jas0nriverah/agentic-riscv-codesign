import unittest
from local_evidence_qa import check
class QATest(unittest.TestCase):
    def test_exact_types(self):
        self.assertTrue(check('{"answer":2}',2)['correct'])
        self.assertTrue(check('{"answer":false}',False)['correct'])
        self.assertFalse(check('{"answer":0}',False)['correct'])
        self.assertFalse(check('{"answer":"false"}',False)['correct'])
    def test_wrong_claim_and_format(self):
        self.assertFalse(check('{"answer":true}',False)['correct'])
        self.assertFalse(check('```json\n{"answer":false}\n```',False)['valid_json'])
        self.assertFalse(check('{"answer":false,"extra":1}',False)['valid_json'])
