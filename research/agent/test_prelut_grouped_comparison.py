import unittest
from prelut_grouped_comparison import folds

class GroupedComparison(unittest.TestCase):
    def test_every_circuit_held_out_once_and_groups_separated(self):
        for axis in ('constant','structure'):
            seen=[]
            group=lambda i: i%4 if axis=='constant' else i//4
            for train,test in folds(axis):
                self.assertEqual(len(train),12);self.assertEqual(len(test),4)
                self.assertFalse(set(train)&set(test))
                self.assertFalse({group(i) for i in train}&{group(i) for i in test})
                seen.extend(test.tolist())
            self.assertEqual(sorted(seen),list(range(16)))
    def test_unknown_axis_rejected(self):
        with self.assertRaises(ValueError):folds('random')

if __name__=='__main__':unittest.main()
