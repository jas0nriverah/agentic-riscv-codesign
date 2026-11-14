"""Authored bounded hypothesis draft, not an LLM planning-success example."""
import copy
import json
from experiment_contract import digest,validate,ENDPOINTS
from review_prelut_router import review


def draft():
    r=review();keys=['metric','incumbent','candidate','reference','denominator','generalization_scope']
    p=dict(candidate=r['candidate'],review_revision=r['revision'],review_sha256=digest(r),action='change_router',
        observations=[dict(evidence_id=e['id'],**{k:e[k] for k in keys}) for e in r['evidence'] if e['regression']],coverage=copy.deepcopy(r['coverage']),
        hypothesis='A small error-prediction gate trained on grouped development residuals may avoid the two reverse-subtraction routing regressions; uncertain cases must remain explicit abstentions.',
        intervention='Fit at most two routing candidates using only consumed grouped predictions. Freeze the selected gate and both expert artifacts before fresh circuits; retain the existing structural router as reference. Do not select experts using fresh measured errors.',
        budget=dict(fits=2,training_labels=0,validation_labels=16,workers=1),
        validation=dict(freeze_predictions_before_labels=True,keep_test_out_of_training=True,retain_negative_results=True,independent_application_claim=False,require_all_endpoints_no_worse=True,endpoints=ENDPOINTS,report_abstentions_and_measurement_cost=True,compare_common_predicted_cases=True))
    return r,p

if __name__=='__main__':
    r,p=draft();print(json.dumps(dict(origin='authored_hypothesis_not_LLM_generated',proposal=p,validation=validate(p,r)),indent=2))
