import unittest
from expand_report_context import expand

class SourceContext(unittest.TestCase):
    def test_source_can_restore_omitted_failure_context(self):
        hit=dict(path='research/agent/comparator-transfer/README.md',text='MAE improves',heading='Fragment')
        r=expand([hit],'3d15b13b',include_source=True)
        self.assertIn('Rejected',r['reports'][0]['text'])
        self.assertIn('false rejection',r['reports'][0]['text'])
        self.assertEqual(expand([hit],'3d15b13b')['reports'],[])
    def test_global_character_bound_and_dedup(self):
        hit=dict(path='research/agent/comparator-transfer/README.md',text='Fragment')
        r=expand([hit,hit],'3d15b13b',include_source=True,max_chars=31)
        self.assertEqual(r['added_characters'],31)
        self.assertEqual(len(r['reports']),1)
        self.assertTrue(r['reports'][0]['truncated'])
    def test_unknown_path_never_read(self):
        r=expand([dict(path='/etc/passwd',text='fragment')],'3d15b13b',include_source=True)
        self.assertEqual(r['reports'],[])

if __name__=='__main__':unittest.main()
