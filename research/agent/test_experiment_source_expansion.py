import unittest
from unittest.mock import patch
from expand_experiment_sources import expand
from evidence_agent import answer

PATHS=['research/agent/README.md','research/agent/a/README.md','research/agent/b/README.md','research/agent/c/README.md']
def fake_git(*args):
    if args[0]=='rev-parse':return 'pinned\n'
    if args[0]=='ls-tree':return '\n'.join(PATHS)
    if args[0]=='show':return 'x'*10000
    raise AssertionError(args)

class Expansion(unittest.TestCase):
    @patch('expand_experiment_sources.git',side_effect=fake_git)
    def test_skip_overview_duplicates_and_bound(self,_):
        r=expand([{'path':p} for p in [PATHS[0],PATHS[1],PATHS[1],PATHS[2],PATHS[3]]],'revision')
        self.assertEqual([v['path'] for v in r['reports']],PATHS[1:3]);self.assertEqual(r['added_characters'],16000)
        self.assertTrue(all(v['truncated'] for v in r['reports']))
    @patch('expand_experiment_sources.git',side_effect=fake_git)
    def test_global_limit(self,_):
        r=expand([{'path':p} for p in PATHS],'revision',max_chars=9000)
        self.assertEqual([len(v['text']) for v in r['reports']],[8000,1000])
    @patch('expand_experiment_sources.git',side_effect=fake_git)
    def test_unknown_paths_and_zero_budget(self,_):
        r=expand([{'path':'https://example.com/README.md'},{'path':'../../README.md'}],'revision')
        self.assertEqual(r['reports'],[])
        self.assertEqual(expand([{'path':PATHS[1]}],'revision',max_chars=0)['reports'],[])
    def test_invalid_limits(self):
        for kwargs in [{'max_reports':3},{'max_chars':16001},{'max_chars':True}]:
            with self.assertRaises(ValueError):expand([],'revision',**kwargs)
    def test_opt_in_keeps_review_authority(self):
        review=dict(revision='frozen',decision='requires_broader_validation',evidence=[])
        with patch('evidence_agent.packet',return_value=review),patch('evidence_agent.FusedIndex') as index,patch('expand_experiment_sources.expand',return_value={'reports':[],'added_characters':0}) as expansion:
            index.return_value.search.return_value=[]
            r=answer('Can we deploy?','addition_pipeline',retrieval='hybrid_reports')
            expansion.assert_called_once_with([],'frozen')
        self.assertFalse(r['execution']['allowed']);self.assertEqual(r['decision'],'requires_broader_validation')

if __name__=='__main__':unittest.main()
