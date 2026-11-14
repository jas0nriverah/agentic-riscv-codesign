import unittest
from prelut_router_proposal import draft
from experiment_contract import validate

class SelectiveContract(unittest.TestCase):
    def test_scoped_draft_valid_but_not_authorized(self):
        r,p=draft();v=validate(p,r)
        self.assertTrue(v['valid']);self.assertFalse(v['execution_authorized']);self.assertFalse(v['hypothesis_verified'])
    def test_wrong_denominator_rejected(self):
        r,p=draft();p['observations'][0]['denominator']=16
        self.assertIn('unsupported_observation',validate(p,r)['errors'])
    def test_wrong_reference_rejected(self):
        r,p=draft();p['observations'][0]['reference']='reverse_subtraction'
        self.assertIn('unsupported_observation',validate(p,r)['errors'])
    def test_scope_upgrade_rejected(self):
        r,p=draft();p['observations'][0]['generalization_scope']='independent_application_validation'
        self.assertIn('unsupported_observation',validate(p,r)['errors'])
    def test_abstentions_cannot_become_predictions(self):
        r,p=draft();p['coverage']['routed']['predicted_count']=16;p['coverage']['routed']['abstained_count']=0
        self.assertIn('unsupported_coverage',validate(p,r)['errors'])
    def test_unresolved_not_silently_removed(self):
        r,p=draft();p['coverage']['reverse_subtraction']['unresolved_after_measurements']=0
        self.assertIn('unsupported_coverage',validate(p,r)['errors'])
    def test_coverage_type_and_required_fields(self):
        r,p=draft();p['coverage']['routed']['unresolved_after_measurements']=False
        self.assertIn('unsupported_coverage',validate(p,r)['errors'])
        r,p=draft();del p['coverage'];self.assertIn('schema',validate(p,r)['errors'])
    def test_common_case_evaluation_required(self):
        r,p=draft();p['validation']['compare_common_predicted_cases']=False
        self.assertIn('validation_contract',validate(p,r)['errors'])

if __name__=='__main__':unittest.main()
