import unittest
from evidence_coverage_eval import coverage

class Coverage(unittest.TestCase):
    def test_wrong_source_cannot_supply_missing_caveat(self):
        q=dict(paths=['right.md'],headings=[],facts=dict(gain=['gain'],scope=['templates']))
        hits=[dict(path='right.md',heading='',text='gain'),dict(path='wrong.md',heading='',text='templates')]
        r=coverage(hits,q)
        self.assertTrue(r['source_hit']);self.assertFalse(r['complete']);self.assertFalse(r['facts']['scope'])
    def test_relevant_passages_can_supply_complementary_facts(self):
        q=dict(paths=['right.md'],headings=[],facts=dict(gain=['GAIN'],scope=['templates','independent']))
        hits=[dict(path='right.md',heading='',text='gain'),dict(path='right.md',heading='',text='related templates')]
        self.assertTrue(coverage(hits,q)['complete'])

if __name__=='__main__':unittest.main()
