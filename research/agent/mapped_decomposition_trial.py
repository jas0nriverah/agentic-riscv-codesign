"""Two-fit target decomposition; inference uses only pre-mapping counts."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from addition_bit_features import features
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent;OUT=HERE/'mapped-decomposition-trial'

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')
def predict(model,vectors):
    base=np.maximum(0,model['positive'].predict(vectors))
    return np.maximum(0,base+model['mapped_residual'].predict(vectors)+model['overhead'].predict(vectors))
def prepare():
    old=json.loads((HERE/'residual-resolution/outcome.json').read_text())
    paths=['mapped-training-targets/outcome.json','residual-resolution/outcome.json','residual-resolution/models.joblib','extreme-add-model/outcome.json','addition_bit_features.py','prelut_learned_router.py']
    paths.extend(f'{p}/{n}.json' for p in old['results'] for n in ('packed-freeze','outcome'))
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(fits=2,workers=1,new_labels=0,source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),rule='Freeze positive linear base,112 rows, eight semantic input features,64-tree residual parameters and seed. Fit mapped LUT minus clipped linear base and packing increment separately; final output=max(0,clipped base+mapped residual+overhead). No intermediate target clipping. Preserve routing and support.',gate='All consumed panels and subgroups: MAE, both tails and32/64/128 budget counts no worse than current residual model, unchanged support. No production promotion or independent validation claim.'))
def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    corpus=json.loads((HERE/'mapped-training-targets/outcome.json').read_text())
    for p,h in corpus['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Training target source changed')
    rows=corpus['rows'];prior=json.loads((HERE/'extreme-add-model/outcome.json').read_text())
    if [r['formula'] for r in rows]!=prior['training_formulas']:raise ValueError('Training identity mismatch')
    x=[r['features'] for r in rows];base=joblib.load(HERE/'residual-resolution/models.joblib');params=base['residual'].get_params()
    model=dict(positive=base['positive'],low=base['low'],high=base['high'],mapped_residual=ExtraTreesRegressor(**params).fit(x,np.asarray([r['mapped_lut4'] for r in rows])-np.maximum(0,base['positive'].predict(x))),overhead=ExtraTreesRegressor(**params).fit(x,[r['packing_increment'] for r in rows]))
    joblib.dump(model,OUT/'models.joblib',compress=3);saved=joblib.load(OUT/'models.joblib')
    if not np.array_equal(predict(model,x),predict(saved,x)):raise ValueError('Saved replay mismatch')
    old=json.loads((HERE/'residual-resolution/outcome.json').read_text());results={};failures=[]
    for panel,r in old['results'].items():
        f=json.loads((HERE/panel/'packed-freeze.json').read_text());ys=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];vs=prior['results'][panel]['semantic_features']
        if set(f['formulas'])&set(prior['training_formulas']):raise ValueError('Training overlap')
        reference=r['responses']['candidate'];candidate=deepcopy(reference)
        for row,form,v in zip(candidate,f['formulas'],vs,strict=True):
            if row['status']=='estimate_only' and features(form)[0]:
                p=float(predict(saved,[v])[0]);row.update(predicted_cells=p,estimated_within_budget=p<=row['cap'],expert='mapped_decomposition')
        groups={};bad=[]
        for name,g in r['comparisons'].items():
            idx=g['indices'];m={arm:score([seq[i] for i in idx],[ys[i] for i in idx]) for arm,seq in [('reference',reference),('candidate',candidate)]};groups[name]=m
            bad.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        results[panel]=dict(responses=dict(reference=reference,candidate=candidate),groups=groups,regressions=bad);failures.extend(f'{panel}:{v}' for v in bad)
        print(panel,score(reference,ys)['metrics']['mae'],score(candidate,ys)['metrics']['mae'],bad)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),fit_count=2,results=results,regressions=failures,passed_gate=not failures,production_promotion=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
