import unittest
from unittest.mock import patch
from expand_report_context import expand

class Expansion(unittest.TestCase):
    def test_links_cannot_escape_or_fetch_remote(self):
        def fake(*args):
            if args[0]=='rev-parse':return 'fixed\n'
            if args[0]=='ls-tree':return 'research/agent/README.md\nresearch/agent/trial/README.md\n'
            if args==('show','fixed:research/agent/trial/README.md'):return 'Evidence with scope caveat.'
            raise AssertionError(args)
        hits=[dict(path='research/agent/README.md',text='[remote](https://bad/README.md) [escape](../../../secret/README.md) [ok](trial/README.md) [again](trial/README.md)')]
        with patch('expand_report_context.git',side_effect=fake):r=expand(hits,'fixed',max_chars=8)
        self.assertEqual(len(r['reports']),1);self.assertEqual(r['added_characters'],8);self.assertTrue(r['reports'][0]['truncated'])
    def test_work_bounds(self):
        for kwargs in [dict(max_reports=3),dict(max_chars=16001),dict(max_reports=True)]:
            with self.assertRaises(ValueError):expand([],'fixed',**kwargs)

if __name__=='__main__':unittest.main()
