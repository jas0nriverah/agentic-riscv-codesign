"""One controlled arithmetic residual fit; all evaluation data remain consumed."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from semantic_add_comparison import candidate_response
from prelut_learned_router import score

HERE = Path(__file__).resolve().parent
OUT = HERE / 'arithmetic-residual-resolution'


def save(name, value):
    with (OUT/name).open('x') as f:
        json.dump(value, f, indent=2); f.write('\n')


def training():
    corpus = json.loads((HERE/'prelut-development-corpus/outcome.json').read_text())['rows']
    app = json.loads((HERE/'xxhash-application/packed-freeze.json').read_text())
    labels = json.loads((HERE/'xxhash-application/outcome.json').read_text())['packed_labels']
    lookup = {r['formula']:r['features'] for r in json.loads((HERE/'xxhash-application/coverage.json').read_text())['rows']}
    return ([r['formula'] for r in corpus] + app['formulas'],
            np.asarray([r['compact'][:8] for r in corpus] + [lookup[f] for f in app['formulas']]),
            np.asarray([r['label'] for r in corpus] + labels))


def budget_regressions(reference, candidate, labels):
    """Compare error counts separately at every integer cap, avoiding cancellation."""
    bad = []
    for cap in range(1, 2049):
        counts = []
        for seq in (reference, candidate):
            supported = [(r['predicted_cells'], y) for r,y in zip(seq, labels, strict=True) if r['status']=='estimate_only']
            counts.append((sum(p<=cap<y for p,y in supported), sum(y<=cap<p for p,y in supported)))
        for j, name in enumerate(('false_acceptance','false_rejection')):
            if counts[1][j] > counts[0][j]:
                bad.append(dict(cap=cap, metric=name, reference=counts[0][j], candidate=counts[1][j]))
    return bad


def prepare():
    previous = json.loads((HERE/'residual-resolution/outcome.json').read_text())
    paths = ['prelut-development-corpus/outcome.json', 'xxhash-application/packed-freeze.json',
             'xxhash-application/outcome.json', 'xxhash-application/coverage.json',
             'xxhash-coverage-expansion/models.joblib', 'prelut-fresh-validation/models.joblib',
             'chained-add-coverage/models.joblib', 'residual-resolution/models.joblib',
             'residual-resolution/outcome.json', 'extreme-add-model/outcome.json',
             'semantic_add_comparison.py', 'prelut_selective_inference.py', 'prelut_learned_router.py',
             'commuted_add_router.py', 'chained_add_router.py', 'prelut_domain_router.py']
    paths.extend(f'{p}/{n}.json' for p in previous['results'] for n in ('packed-freeze','outcome'))
    OUT.mkdir(exist_ok=True)
    save('plan.json', dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},
                          implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                          fits=1, workers=1, trees=64, training_rows=80, new_labels=0,
                          rule='Only arithmetic residual min_samples_leaf changes from2 to1. Freeze positive base, feature bounds, seed, all80 original training rows, other experts and routing.',
                          gate='All seven consumed panels and existing subgroups: unchanged support; no worse MAE, tails, standard budget errors, or error counts at any integer cap1..2048. No promotion based on consumed results.'))


def run():
    plan = json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:
        raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:
            raise ValueError('Source changed: '+p)
    forms,x,y = training()
    if len(forms)!=80 or len(set(forms))!=80:
        raise ValueError('Training identity mismatch')
    old = {k:joblib.load(HERE/p) for k,p in [('reverse_subtraction','prelut-fresh-validation/models.joblib'),('expanded_arithmetic','xxhash-coverage-expansion/models.joblib')]}
    base = old['expanded_arithmetic']
    if not np.array_equal(x.min(0),base['low']) or not np.array_equal(x.max(0),base['high']):
        raise ValueError('Training support mismatch')
    previous = json.loads((HERE/'residual-resolution/outcome.json').read_text())
    for panel in previous['results']:
        if set(forms)&set(json.loads((HERE/panel/'packed-freeze.json').read_text())['formulas']):
            raise ValueError('Evaluation overlap')
    params = base['residual'].get_params()
    if params['min_samples_leaf']!=2 or params['n_estimators']!=64 or params['n_jobs']!=1:
        raise ValueError('Unexpected reference parameters')
    params['min_samples_leaf']=1
    residual = ExtraTreesRegressor(**params).fit(x,y-np.maximum(0,base['positive'].predict(x)))
    joblib.dump(dict(base,residual=residual), OUT/'models.joblib', compress=3)
    model=joblib.load(OUT/'models.joblib')
    if not np.array_equal(residual.predict(x),model['residual'].predict(x)):
        raise ValueError('Saved replay failed')
    challenger=dict(old,expanded_arithmetic=model)
    addition=joblib.load(HERE/'chained-add-coverage/models.joblib')
    semantic=joblib.load(HERE/'residual-resolution/models.joblib')
    vectors=json.loads((HERE/'extreme-add-model/outcome.json').read_text())['results']
    results={}; failures=[]
    for panel,r in previous['results'].items():
        f=json.loads((HERE/panel/'packed-freeze.json').read_text())
        labels=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels']
        responses={}
        for name,experts in [('reference',old),('candidate',challenger)]:
            responses[name]=[candidate_response(experts,addition,semantic,s,raw,sem) for s,raw,sem in zip(f['formulas'],f['features'],vectors[panel]['semantic_features'],strict=True)]
        if responses['reference']!=r['responses']['candidate']:
            raise ValueError('Current baseline replay failed: '+panel)
        bad=[]; comparisons={}
        if [v['status'] for v in responses['reference']]!=[v['status'] for v in responses['candidate']]:
            bad.append('support_changed')
        for group,g in r['comparisons'].items():
            idx=g['indices']; ys=[labels[i] for i in idx]
            seq={k:[v[i] for i in idx] for k,v in responses.items()}
            metrics={k:score(v,ys) for k,v in seq.items()}
            worse=[k for k,v in metrics['reference']['metrics'].items() if metrics['candidate']['metrics'][k]>v+1e-12]
            caps=budget_regressions(seq['reference'],seq['candidate'],ys)
            bad.extend(f'{group}:{k}' for k in worse)
            if caps:bad.append(f'{group}:integer_cap_regressions')
            comparisons[group]=dict(indices=idx,metrics=metrics,budget_regressions=caps)
        results[panel]=dict(responses=responses,comparisons=comparisons,regressions=bad)
        failures.extend(panel+':'+b for b in bad)
        print(panel,{k:score(v,labels)['metrics']['mae'] for k,v in responses.items()},bad)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),
                            model_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),
                            training_formulas=forms,fit_count=1,results=results,regressions=failures,
                            passed_gate=not failures,production_promotion=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);args=p.parse_args();globals()[args.stage]()
