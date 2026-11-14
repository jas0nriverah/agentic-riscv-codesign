import unittest
from unittest.mock import patch
from evidence_agent import answer

class NestedDefault(unittest.TestCase):
    def test_nested_corpus_enabled_without_execution(self):
        review=dict(revision='frozen',decision='requires_broader_validation',evidence=[])
        with patch('evidence_agent.packet',return_value=review),patch('evidence_agent.FusedIndex') as index:
            index.return_value.search.return_value=[]
            response=answer('Where is the latest negative result?','addition_pipeline')
            index.assert_called_once_with('frozen',depth=40,include_nested=True)
        self.assertTrue(response['retrieval']['include_nested']);self.assertFalse(response['execution']['allowed'])
        self.assertEqual(response['decision'],'requires_broader_validation')

if __name__=='__main__':unittest.main()
