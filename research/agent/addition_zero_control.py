"""One-fit placebo: append five constant-zero features to semantic counts."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from addition_bit_features import features
from lut_semantics import semantic_counts
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent;OUT=HERE/'addition-zero-control'

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')

def prepare():
    prior=json.loads((HERE/'residual-resolution/outcome.json').read_text())
    paths=['residual-resolution/outcome.json','residual-resolution/models.joblib','extreme-add-model/outcome.json','lut-semantic-diagnosis/outcome.json','extreme-add-coverage/packed-freeze.json','extreme-add-coverage/outcome.json','extreme-add-coverage/feature-evidence.zip','addition_bit_features.py','lut_semantics.py','prelut_learned_router.py']
    paths.extend(f'{p}/{n}.json' for p in prior['results'] for n in ('packed-freeze','outcome'))
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),fits=1,workers=1,new_labels=0,rule='Freeze112-row linear base and residual hyperparameters. Append five constant-zero columns; same syntax routing. This controls feature-dimensionality/random-split perturbation, not useful added information. One64-tree residual fit. Preserve original support and routing; no threshold tuning.',gate='Compare candidate against current leaf1 model on every existing subgroup MAE, tail and32/64/128 budget count; identical support. Consumed-data diagnostic only; no promotion or independent claim.'))

def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    rows=[r for r in json.loads((HERE/'lut-semantic-diagnosis/outcome.json').read_text())['rows'] if r['role']=='training']
    f=json.loads((HERE/'extreme-add-coverage/packed-freeze.json').read_text());ys=json.loads((HERE/'extreme-add-coverage/outcome.json').read_text())['packed_labels']
    with ZipFile(HERE/'extreme-add-coverage/feature-evidence.zip') as z:
        for i,(form,y) in enumerate(zip(f['formulas'],ys,strict=True)):
            rows.append(dict(formula=form,label=y,semantic=semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate'])))
    prior=json.loads((HERE/'extreme-add-model/outcome.json').read_text())
    if [r['formula'] for r in rows]!=prior['training_formulas']:raise ValueError('Training identity changed')
    x=np.asarray([r['semantic'] for r in rows]);aug=np.asarray([r['semantic']+[0]*5 for r in rows]);y=np.asarray([r['label'] for r in rows])
    base=joblib.load(HERE/'residual-resolution/models.joblib')
    residual=ExtraTreesRegressor(**base['residual'].get_params()).fit(aug,y-np.maximum(0,base['positive'].predict(x)))
    joblib.dump(dict(base,residual=residual),OUT/'models.joblib',compress=3);model=joblib.load(OUT/'models.joblib')
    if not np.array_equal(model['residual'].predict(aug),residual.predict(aug)):raise ValueError('Saved model mismatch')
    old=json.loads((HERE/'residual-resolution/outcome.json').read_text());results={};failures=[]
    for panel,r in old['results'].items():
        f=json.loads((HERE/panel/'packed-freeze.json').read_text());labels=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];vectors=prior['results'][panel]['semantic_features']
        if set(f['formulas'])&set(prior['training_formulas']):raise ValueError('Training overlap')
        reference=r['responses']['candidate'];candidate=deepcopy(reference)
        for row,form,v in zip(candidate,f['formulas'],vectors,strict=True):
            if row['status']=='estimate_only' and features(form)[0]:
                p=max(0,float(max(0,model['positive'].predict([v])[0])+model['residual'].predict([v+[0]*5])[0]))
                row.update(predicted_cells=p,estimated_within_budget=p<=row['cap'],expert='semantic_addition_zero_control')
        metrics={};bad=[]
        for name,g in r['comparisons'].items():
            idx=g['indices'];m={arm:score([seq[i] for i in idx],[labels[i] for i in idx]) for arm,seq in [('reference',reference),('candidate',candidate)]};metrics[name]=m
            bad.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        results[panel]=dict(responses=dict(reference=reference,candidate=candidate),comparisons=metrics,regressions=bad);failures.extend(f'{panel}:{b}' for b in bad)
        print(panel,score(reference,labels)['metrics']['mae'],score(candidate,labels)['metrics']['mae'],bad)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),fit_count=1,results=results,regressions=failures,passed_gate=not failures,production_promotion=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
