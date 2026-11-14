"""Training-only three-neighbor residual baseline, not a TabR replication."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import joblib
import numpy as np
from addition_bit_features import features
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent;OUT=HERE/'domain-retrieval-trial'

def retrieve(x,targets,query,scale,k=3):
    x=np.asarray(x,dtype=float);targets=np.asarray(targets,dtype=float);q=np.asarray(query,dtype=float);scale=np.asarray(scale,dtype=float)
    if x.ndim!=2 or q.shape!=(x.shape[1],) or scale.shape!=q.shape or targets.shape!=(len(x),) or type(k) is not int or k<1:raise ValueError('Invalid shapes or k')
    if not all(np.isfinite(a).all() for a in (x,targets,q,scale)) or np.any(scale<=0):raise ValueError('Invalid numeric inputs')
    d=np.linalg.norm((x-q)/scale,axis=1);exact=np.flatnonzero(d==0)
    idx=exact if len(exact) else np.argsort(d,kind='stable')[:k]
    if not len(idx):raise ValueError('Empty retrieval pool')
    weights=np.ones(len(idx)) if len(exact) else 1/d[idx];weights=weights/weights.sum()
    return float(weights@targets[idx]),dict(indices=idx.tolist(),distances=d[idx].tolist(),weights=weights.tolist())

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')
def prepare():
    old=json.loads((HERE/'residual-resolution/outcome.json').read_text());paths=['mapped-training-targets/outcome.json','residual-resolution/models.joblib','residual-resolution/outcome.json','extreme-add-model/outcome.json','addition_bit_features.py','prelut_learned_router.py']
    paths.extend(f'{p}/{n}.json' for p in old['results'] for n in ('packed-freeze','outcome'))
    OUT.mkdir(exist_ok=True);save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),rule='Fixed k3 inverse Euclidean distance after train-only population standard deviation scaling; zero variance scale1. All exact matches averaged. Retrieve packed-target residuals only from exact addition-domain training rows; preserve scale computed from all112 original rows and fixed base. Preserve routing/support. No k tuning or fitted embedding.',new_labels=0,forest_fits=0,scope='Consumed development ablation inspired by training-example retrieval; not TabR replication or independent validation.'))
def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    rows=json.loads((HERE/'mapped-training-targets/outcome.json').read_text())['rows'];prior=json.loads((HERE/'extreme-add-model/outcome.json').read_text());old=json.loads((HERE/'residual-resolution/outcome.json').read_text());base=joblib.load(HERE/'residual-resolution/models.joblib')
    if [r['formula'] for r in rows]!=prior['training_formulas']:raise ValueError('Training identity changed')
    x=np.asarray([r['features'] for r in rows]);scale=x.std(0);scale[scale==0]=1;targets=np.asarray([r['packed_cells'] for r in rows])-np.maximum(0,base['positive'].predict(x));pool=[i for i,r in enumerate(rows) if features(r['formula'])[0]];x=x[pool];targets=targets[pool];results={};failures=[]
    for panel,r in old['results'].items():
        f=json.loads((HERE/panel/'packed-freeze.json').read_text());ys=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];vs=prior['results'][panel]['semantic_features']
        if set(f['formulas'])&set(prior['training_formulas']):raise ValueError('Training overlap')
        ref=r['responses']['candidate'];seq=deepcopy(ref);neighbors={}
        for i,(row,form,v) in enumerate(zip(seq,f['formulas'],vs,strict=True)):
            if row['status']=='estimate_only' and features(form)[0]:
                residual,neighbors[i]=retrieve(x,targets,v,scale);p=max(0,float(max(0,base['positive'].predict([v])[0])+residual));row.update(predicted_cells=p,estimated_within_budget=p<=row['cap'],expert='retrieved_residual')
        groups={};bad=[]
        for name,g in r['comparisons'].items():
            idx=g['indices'];m={a:score([s[i] for i in idx],[ys[i] for i in idx]) for a,s in [('reference',ref),('candidate',seq)]};groups[name]=m;bad.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        results[panel]=dict(responses=seq,neighbors=neighbors,groups=groups,regressions=bad);failures.extend(f'{panel}:{v}' for v in bad);print(panel,score(ref,ys)['metrics']['mae'],score(seq,ys)['metrics']['mae'],bad)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),scale=scale.tolist(),training_formulas=[rows[i]['formula'] for i in pool],original_training_indices=pool,results=results,regressions=failures,passed_gate=not failures,production_promotion=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
