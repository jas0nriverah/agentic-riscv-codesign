"""Authored experiment draft, grounded in the current comparator review."""
import json
from experiment_contract import validate,digest,ENDPOINTS
from review_comparator import review

def draft():
    r=review()
    return r,dict(candidate=r['candidate'],review_revision=r['revision'],review_sha256=digest(r),action='add_training',
        observations=[dict(evidence_id=e['id'],metric=e['metric'],incumbent=e['incumbent'],candidate=e['candidate']) for e in r['evidence'] if e['regression']],
        hypothesis='Measured transformed-input comparator coverage may reduce subgroup underprediction without adding cap64 errors.',
        intervention='Add a bounded batch spanning transformed full-width inputs and nested comparison thresholds; retain the fixed model and features.',
        budget=dict(fits=2,training_labels=16,validation_labels=16,workers=1),
        validation=dict(freeze_predictions_before_labels=True,keep_test_out_of_training=True,retain_negative_results=True,independent_application_claim=False,require_all_endpoints_no_worse=True,endpoints=ENDPOINTS))

if __name__=="__main__":
    review_packet,proposal=draft()
    print(json.dumps(dict(proposal=proposal,validation=validate(proposal,review_packet),origin="authored_hypothesis_not_LLM_generated"),indent=2))
