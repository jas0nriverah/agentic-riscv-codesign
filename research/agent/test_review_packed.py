import unittest
from unittest.mock import patch
import review_packed as reviewer

class PackedReview(unittest.TestCase):
    def test_structural_budget_failure_blocks_global_replacement(self):
        r=reviewer.review()
        self.assertEqual(r['decision'],'reject_global_replacement')
        self.assertFalse(r['consumed_training_eligible_as_independent_test'])
        self.assertEqual(len(r['new_false_acceptances']),4)
        self.assertTrue(all(x['cap']==128 and x['panel']=='packed-structural' for x in r['new_false_acceptances']))
        self.assertFalse(any(e['regression'] for e in r['evidence'] if e['panel']=='packed-expansion'))
    def test_consumed_label_tamper_rejected(self):
        original=reviewer.git
        def changed(*args):
            text=original(*args)
            if args[0]=='show' and args[1].endswith('packed-validation/outcome.json'):
                return text+' '
            return text
        with patch.object(reviewer,'git',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'Training source hash'): reviewer.review()
    def test_incomplete_predictions_rejected(self):
        with self.assertRaises(ValueError): reviewer.scores([1]*15,[1]*16)
        with self.assertRaises(ValueError): reviewer.scores([float('nan')]*16,[1]*16)

if __name__=='__main__': unittest.main()
