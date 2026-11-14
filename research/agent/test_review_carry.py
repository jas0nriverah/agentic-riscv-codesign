import json
from pathlib import Path
import unittest
from review_carry import metrics, review

class CarryReview(unittest.TestCase):
    def test_real_regression_is_retained(self):
        result=review()
        failed=[r for r in result['evidence'] if r['regression']]
        self.assertEqual(result['decision'],'hold_for_regression')
        self.assertEqual([(r['scope'],r['metric']) for r in failed],[('carry-transfer','template_3_mae')])
        self.assertAlmostEqual(failed[0]['candidate']-failed[0]['incumbent'],0.328333333333334)
    def test_incomplete_or_nonfinite_panel_rejected(self):
        folder=Path(__file__).parent/'carry-transfer'
        freeze=json.loads((folder/'freeze.json').read_text())
        outcome=json.loads((folder/'outcome.json').read_text())
        freeze['predictions']['coverage'][0]=float('nan')
        with self.assertRaises(ValueError): metrics(freeze,outcome,'coverage')
        freeze['predictions']['coverage'].pop()
        with self.assertRaises(ValueError): metrics(freeze,outcome,'coverage')

if __name__=='__main__': unittest.main()
