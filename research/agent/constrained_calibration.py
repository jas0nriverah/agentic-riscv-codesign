"""Fit a template-level interpolation weight using earlier cross-fitted residuals."""
import json
from statistics import mean
from calibration_policy_eval import load_record, PRIOR, SCORING


def fit(rows):
    limit = max(0, max(r['measured']-r['base'] for r in rows))
    upper = 1.
    roots = {0.}
    for r in rows:
        delta = r['adjusted']-r['base']
        if delta < 0:
            upper = min(upper, (limit-r['measured']+r['base'])/(-delta))
        if delta:
            roots.add((r['measured']-r['base'])/delta)
    upper = max(0.,upper)
    candidates = sorted({upper} | {v for v in roots if 0 <= v <= upper})
    def loss(weight):
        return mean(abs(r['base']+weight*(r['adjusted']-r['base'])-r['measured']) for r in rows)
    weight = min(candidates,key=loss)
    tail = max(0,max(r['measured']-r['base']-weight*(r['adjusted']-r['base']) for r in rows))
    assert tail <= limit+1e-9
    return dict(weight=weight, maximum_feasible_weight=upper,prior_tail_limit=limit,
                prior_mae=loss(weight),prior_base_mae=loss(0))


def main():
    prior = load_record(PRIOR,'residual-support.json')
    rules = {t:fit([r for r in prior['cases'] if r['template']==t]) for t in prior['templates']}
    frozen=load_record(SCORING,'calibration-gate-pilot/freeze.json')
    p=[base+rules[t]['weight']*(adj-base) for t,base,adj in zip(frozen['templates'],frozen['base'],frozen['adjusted'],strict=True)]
    later=load_record(SCORING,'calibration-gate-pilot/outcome.json')
    y=later['labels']
    assert len(y)==len(p)==16
    for cap in (32,64,128):
        assert all((v<=cap)==(b<=cap) for v,b in zip(p,frozen['base']))
    def metrics(ids, values):
        return dict(mae=mean(abs(values[i]-y[i]) for i in ids),
                    positive_mape=mean(100*abs(values[i]-y[i])/y[i] for i in ids if y[i]>0),
                    worst_under=max(0,max(y[i]-values[i] for i in ids)))
    return dict(prior_revision=PRIOR, evaluation_revision=SCORING,rules=rules,predictions=p,
                scores={name:metrics(range(len(p)),values) for name,values in
                        [('base',frozen['base']),('full',frozen['adjusted']),('constrained',p)]},
                per_template={t:metrics([i for i,n in enumerate(frozen['templates']) if n==t],p) for t in rules})


if __name__=='__main__':
    print(json.dumps(main(),indent=2,allow_nan=False))
