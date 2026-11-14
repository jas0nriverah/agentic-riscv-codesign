import json
from pathlib import Path
import unittest
import joblib
import numpy as np
HERE=Path(__file__).resolve().parent

class ControlledResidualArtifact(unittest.TestCase):
    def test_only_leaf_parameter_changes(self):
        old=joblib.load(HERE/'extreme-add-model/models.joblib');new=joblib.load(HERE/'residual-resolution/models.joblib')
        a=old['residual'].get_params();b=new['residual'].get_params()
        self.assertEqual({k for k in a if a[k]!=b[k]},{'min_samples_leaf'})
        self.assertEqual((a['min_samples_leaf'],b['min_samples_leaf']),(2,1))
        for key in ['low','high']:np.testing.assert_array_equal(old[key],new[key])
        for attr in ['mean_','scale_']:np.testing.assert_array_equal(getattr(old['positive'][0],attr),getattr(new['positive'][0],attr))
        np.testing.assert_array_equal(old['positive'][1].coef_,new['positive'][1].coef_)
        self.assertEqual(old['positive'][1].intercept_,new['positive'][1].intercept_)
    def test_declared_budget_counts_and_coverage_unchanged(self):
        d=json.loads((HERE/'residual-resolution/outcome.json').read_text())
        for r in d['results'].values():
            base=r['overall']['coverage_reference'];new=r['overall']['candidate']
            self.assertEqual(base['indices'],new['indices'])
            for k,v in base['metrics'].items():
                if k.startswith('cap'):self.assertEqual(v,new['metrics'][k])
    def test_regression_not_promoted(self):
        d=json.loads((HERE/'residual-resolution/outcome.json').read_text())
        self.assertFalse(d['passed_gate']);self.assertTrue(d['regressions']);self.assertFalse(d['production_promotion']);self.assertEqual(d['fit_count'],1)

if __name__=='__main__':unittest.main()
