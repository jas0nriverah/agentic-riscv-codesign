import unittest
from retrieve import corpus

class NestedCorpus(unittest.TestCase):
    def test_expansion_preserves_existing_and_adds_pinned_reports(self):
        args=dict(include_tables=True,revision='d3434cf8',include_agent=True)
        old=corpus(**args);new=corpus(**args,include_nested=True)
        key=lambda r:(r['path'],r['line'],r['text'])
        self.assertTrue({key(r) for r in old}<={key(r) for r in new})
        self.assertEqual(len(new),len({key(r) for r in new}))
        target='research/agent/arithmetic-transfer/README.md'
        self.assertNotIn(target,{r['path'] for r in old})
        self.assertIn(target,{r['path'] for r in new})
        self.assertTrue(all(r['path'].endswith('README.md') for r in new))

if __name__=='__main__':unittest.main()
