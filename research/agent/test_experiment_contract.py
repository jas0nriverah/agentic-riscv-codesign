import copy
import unittest
from experiment_contract import validate,digest,ENDPOINTS
from review_comparator import review


from comparator_proposal import draft

class Contract(unittest.TestCase):
    def test_valid_draft_does_not_authorize_execution(self):
        r,p=draft();v=validate(p,r)
        self.assertTrue(v['valid']);self.assertFalse(v['execution_authorized']);self.assertFalse(v['hypothesis_verified'])
    def test_all_regressions_required(self):
        r,p=draft();p['observations'].pop()
        self.assertIn('omitted_regression',validate(p,r)['errors'])
    def test_invented_number_rejected(self):
        r,p=draft();p['observations'][0]['candidate']=0.0
        self.assertIn('unsupported_observation',validate(p,r)['errors'])
    def test_stale_review_rejected(self):
        r,p=draft();p['review_revision']='HEAD'
        self.assertIn('review_identity',validate(p,r)['errors'])
    def test_budget_bool_rejected(self):
        r,p=draft();p['budget']['fits']=True
        self.assertIn('budget_exceeded',validate(p,r)['errors'])
    def test_validation_cannot_be_dropped(self):
        r,p=draft();p['validation']['freeze_predictions_before_labels']=False
        self.assertIn('validation_contract',validate(p,r)['errors'])
    def test_integer_cannot_impersonate_boolean_commitment(self):
        r,p=draft();p['validation']['freeze_predictions_before_labels']=1
        self.assertIn('validation_contract',validate(p,r)['errors'])
    def test_unknown_command_rejected(self):
        r,p=draft();p['action']='execute_shell'
        self.assertIn('unknown_action',validate(p,r)['errors'])

if __name__=='__main__':unittest.main()
