import unittest
from budget_priority import select
from budget_priority_diagnostic import score
class BudgetPriority(unittest.TestCase):
    def test_priority_and_order_invariance(self):
        rows=[dict(formula='a',prediction=64.1),dict(formula='b',prediction=10),dict(formula='c',prediction=32.2)]
        self.assertEqual([r['formula'] for r in select(rows,2)],['a','c'])
        self.assertEqual(select(rows,2),select(list(reversed(rows)),2))
    def test_measured_labels_cannot_enter_selector(self):
        with self.assertRaises(ValueError):select([dict(formula='a',prediction=64,measured=66)],1)
    def test_invalid_inputs(self):
        for value in [float('nan'),float('inf'),-1,True]:
            with self.assertRaises(ValueError):select([dict(formula='a',prediction=value)],1)
        with self.assertRaises(ValueError):select([dict(formula='a',prediction=64)]*2,1)
        with self.assertRaises(ValueError):select([],1)
    def test_unselected_errors_remain(self):
        rows=[dict(formula='a',prediction=63,measured=65),dict(formula='b',prediction=62,measured=66)]
        r=score(rows,['a'])['budget_errors'][64]
        self.assertEqual(r['caught_false_accept'],1);self.assertEqual(r['remaining_false_accept'],1)
if __name__=='__main__':unittest.main()
