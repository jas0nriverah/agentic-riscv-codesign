"""Validate a bounded proposal against reviewed observations, not retrieved claims."""
import json
from hashlib import sha256

ENDPOINTS=['pooled_mae','subgroup_mae','worst_underprediction','worst_overprediction','cap32_false_accept','cap32_false_reject','cap64_false_accept','cap64_false_reject','cap128_false_accept','cap128_false_reject']
FIELDS={'candidate','review_revision','review_sha256','action','observations','hypothesis','intervention','budget','validation'}

def digest(review):return sha256(json.dumps(review,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def validate(proposal,review):
    errors=[]
    selective='coverage' in review
    fields=FIELDS|({'coverage'} if selective else set())
    if not isinstance(proposal,dict) or set(proposal)!=fields:
        return dict(valid=False,errors=['schema'],execution_authorized=False,hypothesis_verified=False)
    if proposal['candidate']!=review['candidate'] or proposal['review_revision']!=review['revision'] or proposal['review_sha256']!=digest(review):errors.append('review_identity')
    if proposal['action'] not in ('add_training','change_features','change_router','abstain'):errors.append('unknown_action')
    if selective and json.dumps(proposal['coverage'],sort_keys=True)!=json.dumps(review['coverage'],sort_keys=True):errors.append('unsupported_coverage')
    observation_keys={'metric','incumbent','candidate'}|({'reference','denominator','generalization_scope'} if selective else set())
    evidence={e['id']:e for e in review['evidence']}
    seen=set()
    if not isinstance(proposal['observations'],list):errors.append('observations_schema')
    else:
        for row in proposal['observations']:
            if not isinstance(row,dict) or set(row)!=({'evidence_id'}|observation_keys):
                errors.append('observation_schema');continue
            ident=row['evidence_id']
            if not isinstance(ident,str) or ident not in evidence or ident in seen:
                errors.append('unknown_or_duplicate_citation');continue
            seen.add(ident);e=evidence[ident]
            if any(row[k]!=e.get(k) or type(row[k])!=type(e.get(k)) for k in observation_keys):errors.append('unsupported_observation')
        if not set(review['regression_ids'])<=seen:errors.append('omitted_regression')
    for name in ('hypothesis','intervention'):
        if not isinstance(proposal[name],str) or not 1<=len(proposal[name])<=2000:errors.append(name)
    budget=proposal['budget']
    limits={'fits':2,'training_labels':16,'validation_labels':16,'workers':1}
    if not isinstance(budget,dict) or set(budget)!=set(limits):errors.append('budget_schema')
    else:
        if any(type(budget[k]) is not int or not 0<=budget[k]<=v for k,v in limits.items()):errors.append('budget_exceeded')
        if proposal['action']=='abstain':
            if any(budget.values()):errors.append('abstention_has_compute')
        elif budget['validation_labels']!=16 or budget['workers']!=1:errors.append('missing_validation_budget')
    expected=dict(freeze_predictions_before_labels=True,keep_test_out_of_training=True,retain_negative_results=True,independent_application_claim=False,require_all_endpoints_no_worse=True,endpoints=ENDPOINTS)
    if selective:expected.update(report_abstentions_and_measurement_cost=True,compare_common_predicted_cases=True)
    if json.dumps(proposal['validation'],sort_keys=True)!=json.dumps(expected,sort_keys=True):errors.append('validation_contract')
    return dict(valid=not errors,errors=errors,execution_authorized=False,hypothesis_verified=False,
                status='proposal_requires_preregistered_circuits_and_fresh_evaluation' if not errors else 'rejected',
                limitation='Checks identity, copied observations and declared bounds only; does not prove the hypothesis, enforce a future run, or approve model promotion.')
