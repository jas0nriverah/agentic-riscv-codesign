import unittest
from budget_consensus_audit import select, evaluate


class AuditTest(unittest.TestCase):
    def test_disagreement_priority(self):
        rows = [[63.9, 63.9], [60, 70], [None, None]]
        self.assertEqual(select(rows, 64, 1), [1])
        self.assertEqual(select(rows, 64, 1, 'boundary'), [0])

    def test_wrong_consensus_not_safe(self):
        result = evaluate([[60, 61], [60, 70], [None, None]], [80, 80, 10], 64, [], True)
        self.assertEqual(result['false_accept'], 1)
        self.assertEqual(result['wrong_unanimous'], 1)
        self.assertEqual(result['unresolved'], 2)
        self.assertEqual(result['automated'], 1)

    def test_measurement_and_cap_equality(self):
        result = evaluate([[64, 64], [66, 66]], [64, 60], 64, [1], True)
        self.assertEqual(result['measured'], 1)
        self.assertEqual(result['false_accept']+result['false_reject'], 0)
        self.assertEqual(result['wrong_unanimous'], 1)

    def test_invalid(self):
        for rows, cap, budget in [([[float('nan')]],64,4), ([[1]],True,4), ([[1]],64,-1)]:
            with self.assertRaises(ValueError):
                select(rows,cap,budget)

if __name__ == '__main__':
    unittest.main()
