import unittest
import numpy as np
from reverse_regime_model import features, fit, predict_one

class RegimeModelTests(unittest.TestCase):
    def test_unsigned_alias_and_scope(self):
        self.assertEqual(features('sub(addi(0,-128),in0)'), features('sub(addi(0,4294967168),in0)'))
        for formula in ['sub(in0,in1)', 'sub(addi(0,-1),in0)', 'addi(or(in0,in1),1)']:
            self.assertIsNone(features(formula))
            self.assertEqual(predict_one(formula, {}, 64.06), 64.06)

    def test_rank_deficient_data_rejected(self):
        with self.assertRaisesRegex(ValueError, 'not identified'):
            fit([dict(formula='sub(addi(0,2),in0)', packed_logic_cells=65)])

    def test_boundary_hypotheses_are_explicit(self):
        patterns = ['sub(addi(0,{}),in0)', 'sub(addi(0,{}),slli(in0,1))',
                    'xor(sub(addi(0,{}),in0),in1)', 'sub(addi(0,{}),srli(in0,3))']
        for pattern, boundary, column in zip(patterns, [30,29,30,27], [6,6,6,7]):
            self.assertEqual(features(pattern.format((1 << (boundary-1))-1))[column], 0)
            self.assertEqual(features(pattern.format((1 << boundary)-1))[column], 1)

if __name__ == '__main__': unittest.main()
