import unittest
from unittest.mock import Mock
import numpy as np
from prelut_selective_inference import infer

class SelectiveInference(unittest.TestCase):
    def model(self):
        return dict(low=np.zeros(8),high=np.ones(8),positive=Mock(),residual=Mock())
    def test_abstention_has_no_verdict_and_never_calls_predictors(self):
        m=self.model();r=infer(m,[2]*8,64)
        self.assertEqual(r['status'],'requires_measurement');self.assertIsNone(r['predicted_cells']);self.assertIsNone(r['estimated_within_budget'])
        m['positive'].predict.assert_not_called();m['residual'].predict.assert_not_called()
    def test_supported_estimate_is_not_certified(self):
        m=self.model();m['positive'].predict.return_value=[63.9];m['residual'].predict.return_value=[.2]
        r=infer(m,[1]*8,64);self.assertFalse(r['estimated_within_budget']);self.assertFalse(r['certified'])
    def test_invalid_inputs_fail_closed(self):
        for x,cap in [([float('nan')]*8,64),([-1]*8,64),([0]*7,64),([0]*8,True),([0]*8,0)]:
            with self.assertRaises(ValueError):infer(self.model(),x,cap)
    def test_bad_bounds_and_outputs_fail(self):
        m=self.model();m['high'][0]=-1
        with self.assertRaises(ValueError):infer(m,[0]*8,64)
        m=self.model();m['positive'].predict.return_value=[float('inf')];m['residual'].predict.return_value=[0]
        with self.assertRaises(ValueError):infer(m,[0]*8,64)

if __name__=='__main__':unittest.main()
