"""Emit a citation-addressable model prompt from a time-scoped candidate review."""
import argparse
import json
from review_proposal import CANDIDATES, CUTOFF, review


def packet(candidate, revision):
    if candidate == "model_followups":
        from review_model_followups import review as followup_review, CUTOFF as followup_cutoff
        result = followup_review(followup_cutoff if revision == CUTOFF else revision)
        result["task"] = "Use the failed experiments as constraints on the next hypothesis. Address every cited regression, retain paired-seed controls, distinguish tests from model gates, and keep fresh labels separate. No promotion, cherry-picking or execution authority."
        return result
    if candidate == "budget_policy":
        from review_budget_policy import review as budget_review, CUTOFF as budget_cutoff
        result = budget_review(budget_cutoff if revision == CUTOFF else revision)
        result["task"] = "Evaluate bounded measurement allocation without hiding unresolved cases or false rejections. Preserve consumed-data scope; do not claim improved ML accuracy or calibrated safety. Freeze any independent sampling and decision rule before new labels."
        return result
    if candidate == "addition_pipeline":
        from review_addition_pipeline import review as addition_review, CUTOFF as addition_cutoff
        result = addition_review(addition_cutoff if revision == CUTOFF else revision)
        result["task"] = "Address every cited boundary subgroup regression while retaining earlier gains and budget endpoints. Preserve synthetic versus application-adaptation scope, all denominators, the two changed LZ4 cases and the failed global replacement. Propose broader boundary and application validation with bounded compute; no production or research-superiority claim."
        return result
    if candidate == "prelut_router":
        from review_prelut_router import review as router_review, CUTOFF as router_cutoff
        result = router_review(router_cutoff if revision == CUTOFF else revision)
        result["task"] = "Address the cited common-case regressions without hiding coverage or measurement costs. Keep abstentions unresolved, distinguish training expansion from independent application transfer, and retain the original xxHash failure. Propose a bounded fresh evaluation; no promotion or execution authority."
        return result
    if candidate == "reverse_regime":
        from review_reverse_regime import review as regime_review, CUTOFF as regime_cutoff
        result = regime_review(regime_cutoff if revision == CUTOFF else revision)
        result["task"] = "Address all failures against both the coverage forest and prior expert, including the new cap32 false acceptance. Diagnose mapping and packing before proposing another threshold. Training fit is not validation; both old panels are consumed. Require bounded compute, frozen predictions before new labels, and every subgroup, tail and budget endpoint."
        return result
    if candidate == "comparator_coverage":
        from review_comparator import review as comparator_review, CUTOFF as comparator_cutoff
        result = comparator_review(comparator_cutoff if revision == CUTOFF else revision)
        result["task"] = "Address the transformed-input subgroup regression and new cap64 false rejection. Cite both comparator panels; do not present the initial66% gain as general transfer. Require unchanged controls, prediction-before-label fresh validation, all subgroup and budget endpoints, bounded compute and application applicability. Retain consumed-panel regressions."
        return result
    if candidate == "shift_expert":
        from review_shift_expert import review as shift_review, CUTOFF as shift_cutoff
        result = shift_review(shift_cutoff if revision == CUTOFF else revision)
        result["task"] = "Freeze this unchanged expert on a new application source selected without looking at predicted gains. Heatshrink covers zero of24 extracted computations: retain this failure. Report complete-pool applicability before choosing any accuracy sample, automatic budget errors and measurement costs. Do not count consumed jsmn evidence as independent or synthetic nonregression as production approval."
        return result
    if candidate == "arithmetic_coverage":
        from review_arithmetic import review as arithmetic_review, CUTOFF as arithmetic_cutoff
        result = arithmetic_review(arithmetic_cutoff if revision == CUTOFF else revision)
        result["task"] = "Address the cited shifted-add/add subgroup and overprediction regressions without losing budget gains. Require fresh prediction-before-label evaluation and independent application validation; keep compute bounded."
        return result
    if candidate == "packed_expansion":
        from review_packed import review as packed_review, CUTOFF as packed_cutoff
        result = packed_review(packed_cutoff if revision == CUTOFF else revision)
        result["task"] = "Propose a bounded intervention addressing the cited structural-transfer regressions and new false acceptances. Keep consumed labels out of independent evaluation. Preserve subgroup, average, tail and packed-budget endpoints; require fresh composition and application validation."
        return result
    if candidate == "carry":
        from review_carry import review as carry_review, CUTOFF as carry_cutoff
        result = carry_review(carry_cutoff if revision == CUTOFF else revision)
        result["task"] = "Propose one bounded follow-up addressing cited regression IDs. Preserve all resource-budget endpoints and subgroup reporting. Declare fresh validation, compute limits and failure conditions. Do not infer physical fit from resource lower bounds."
        return result
    result = review('Which measured regressions should the next experiment address?',
                    revision, candidate_id=candidate)
    evidence = []
    for item in result['reviews']:
        for metric, values in item['comparisons'].items():
            evidence.append(dict(id=f'E{len(evidence)+1}', scope=item['scope'], metric=metric,
                                 incumbent=values[0], candidate=values[1], path=item['source'],
                                 report_line=item['passage_line']))
    return dict(candidate=candidate, revision=result['revision'], evidence=evidence,
                task='Propose one label-free inference change. Cite evidence IDs for empirical claims. Give a falsifiable prediction, comparison, failure conditions and compute limit. Return insufficient_evidence when the records are insufficient.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', choices=[*CANDIDATES, 'model_followups', 'budget_policy', 'carry', 'packed_expansion', 'arithmetic_coverage', 'shift_expert', 'comparator_coverage', 'reverse_regime', 'prelut_router', 'addition_pipeline'])
    parser.add_argument('--revision', default=CUTOFF)
    args = parser.parse_args()
    print(json.dumps(packet(args.candidate, args.revision), indent=2))
