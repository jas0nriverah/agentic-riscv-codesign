"""Freeze current reference versus exact specialist, then audit fresh labels."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import joblib
from lut_semantics import semantic_counts
from prelut_selective_inference import infer
from power_exact_specialist import estimate
from prelut_learned_router import score
from residual_integer_audit import counts
HERE=Path(__file__).resolve().parent;OUT=HERE/'power-syntax-validation'

def freeze():
    f=json.loads((OUT/'packed-freeze.json').read_text());base=joblib.load(HERE/'residual-resolution/models.joblib');model=json.loads((HERE/'power-exact-specialist/model.json').read_text());reference=[];candidate=[];vectors=[]
    with ZipFile(OUT/'feature-evidence.zip') as z:
        for i,form in enumerate(f['formulas']):
            v=semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate']);vectors.append(v);r=infer(base,v,64);c=deepcopy(r);e=estimate(model,form)
            if e is None or e['extrapolation']:raise ValueError('Expected interpolation-domain circuit')
            if r['status']=='estimate_only':c.update(predicted_cells=e['prediction'],estimated_within_budget=e['prediction']<=64)
            reference.append(r);candidate.append(c)
    paths=['power-syntax-validation/plan.json','power-syntax-validation/packed-freeze.json','power-syntax-validation/feature-evidence.zip','residual-resolution/models.joblib','power-exact-specialist/model.json','power_exact_specialist.py','lut_semantics.py','prelut_selective_inference.py']
    with (OUT/'exact-predictions.json').open('x') as out:json.dump(dict(formulas=f['formulas'],semantic_features=vectors,responses=dict(reference=reference,candidate=candidate),source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths}),out,indent=2);out.write('\n')
def audit():
    f=json.loads((OUT/'exact-predictions.json').read_text());o=json.loads((OUT/'outcome.json').read_text());ys=o['packed_labels']
    for p,h in f['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Prediction source changed')
    base=joblib.load(HERE/'residual-resolution/models.joblib');model=json.loads((HERE/'power-exact-specialist/model.json').read_text())
    for i,(form,v) in enumerate(zip(f['formulas'],f['semantic_features'],strict=True)):
        r=infer(base,v,64);c=deepcopy(r);e=estimate(model,form)
        if r['status']=='estimate_only':c.update(predicted_cells=e['prediction'],estimated_within_budget=e['prediction']<=64)
        if r!=f['responses']['reference'][i] or c!=f['responses']['candidate'][i]:raise ValueError('Frozen prediction replay mismatch')
    groups={};failures=[]
    for name,idx in {'pooled':list(range(16)),**{f'shift_pair{i}':[2*i,2*i+1] for i in range(8)}}.items():
        m={a:score([s[i] for i in idx],[ys[i] for i in idx]) for a,s in f['responses'].items()};groups[name]=m
        if m['reference'].get('indices')!=m['candidate'].get('indices'):failures.append(name+':coverage')
        failures.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
    grids={a:counts(s,ys)[0] for a,s in f['responses'].items()};worse={k:[i+1 for i in range(2048) if grids['candidate'][k][i]>grids['reference'][k][i]] for k in grids['reference']}
    result=dict(prediction_freeze_sha256=sha256((OUT/'exact-predictions.json').read_bytes()).hexdigest(),groups=groups,regressions=failures,worse_integer_caps=worse,passed=not failures and not any(worse.values()),rtl_checks=o['rtl_checks'],production_promotion=False,scope='Operand-order/input-renaming robustness on semantic variants of consumed computations; not independent circuit or application transfer.')
    with (OUT/'exact-audit.json').open('x') as out:json.dump(result,out,indent=2);out.write('\n')
    print(groups['pooled'],worse,'passed',result['passed'])
if __name__=='__main__':
    import sys
    globals()[sys.argv[1]]()
