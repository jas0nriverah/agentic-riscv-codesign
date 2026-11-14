import unittest
import numpy as np
from prelut_integer_policy import integer_predictions

class IntegerPolicy(unittest.TestCase):
    def test_ties_are_even(self):
        np.testing.assert_array_equal(integer_predictions([31.5,32.5,33.5,64.0039]),[32,32,34,64])
    def test_invalid_predictions_rejected(self):
        for value in [[float('nan')],[float('inf')],[-1],[[1,2]]]:
            with self.assertRaises(ValueError):integer_predictions(value)
    def test_rounding_can_change_budget_decision(self):
        raw=np.asarray([32.1,64.0039]);rounded=integer_predictions(raw)
        truth=np.asarray([33,64]);caps=np.asarray([32,64])
        self.assertEqual(int(sum((raw<=caps)&(truth>caps))),0)
        self.assertEqual(int(sum((rounded<=caps)&(truth>caps))),1)
        self.assertEqual(int(sum((raw>caps)&(truth<=caps))),1)
        self.assertEqual(int(sum((rounded>caps)&(truth<=caps))),0)

if __name__=='__main__':unittest.main()
