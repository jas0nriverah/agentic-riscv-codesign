import unittest
from disagreement_priority import select

class DisagreementPriority(unittest.TestCase):
    def test_disagreement_precedes_large_agreeing_spread(self):
        rows=[dict(formula='a',predictions={'x':31,'y':33}),dict(formula='b',predictions={'x':1,'y':30})]
        self.assertEqual(select(rows,k=1)[0]['formula'],'a')
    def test_order_invariance(self):
        rows=[dict(formula=f,predictions={'x':31,'y':33}) for f in ['a','b','c']]
        expected=select(rows,k=2)
        changed=[dict(formula=r['formula'],predictions=dict(reversed(list(r['predictions'].items())))) for r in reversed(rows)]
        self.assertEqual(select(changed,k=2),expected)
    def test_measurement_leakage_rejected(self):
        with self.assertRaises(ValueError):select([dict(formula='a',predictions={'x':1,'y':2},label=3)],k=1)
    def test_invalid_committee_and_budget(self):
        good=dict(formula='a',predictions={'x':1,'y':2})
        for rows in [[good,good],[good,dict(formula='b',predictions={'x':1,'z':2})],[dict(formula='a',predictions={'x':float('nan'),'y':2})]]:
            with self.assertRaises(ValueError):select(rows,k=1)
        with self.assertRaises(ValueError):select([good],k=2)
        self.assertEqual(select([good],k=0),[])

if __name__=='__main__':unittest.main()
