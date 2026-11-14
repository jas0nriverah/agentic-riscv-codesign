"""One-fit ablation: leaf size1 instead of2, with frozen112-row linear base."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from lut_semantics import semantic_counts
from semantic_add_comparison import candidate_response,PANELS
from prelut_learned_router import score

HERE=Path(__file__).resolve().parent;OUT=HERE/'residual-resolution'

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')

def prepare():
    paths=['extreme-add-model/models.joblib','extreme-add-model/outcome.json','lut-semantic-diagnosis/outcome.json','extreme-add-coverage/feature-evidence.zip','extreme-add-coverage/outcome.json','extreme-add-coverage/packed-freeze.json','semantic_add_comparison.py','prelut_learned_router.py','prelut_selective_inference.py','commuted_add_router.py','chained_add_router.py','lut_semantics.py','prelut-fresh-validation/models.joblib','xxhash-coverage-expansion/models.joblib','chained-add-coverage/models.joblib']
    paths.extend(f'{p}/{f}.json' for p in PANELS for f in ['packed-freeze','outcome'])
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),fits=1,workers=1,new_labels=0,
        rule='Freeze112-row linear model, descriptors, bounds and training labels; change only residual ExtraTrees min_samples_leaf2 to1. Retain64 trees and existing seed. No tuning or rounding.',
        references=['raw96','semantic96','semantic112_leaf2'],scope='Consumed development comparison on seven panels. Every reference, subgroup, tail and budget count must be no worse with unchanged coverage. No independent improvement claim.'))

def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Implementation changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    prior=json.loads((HERE/'extreme-add-model/outcome.json').read_text());base=joblib.load(HERE/'extreme-add-model/models.joblib')
    rows=[r for r in json.loads((HERE/'lut-semantic-diagnosis/outcome.json').read_text())['rows'] if r['role']=='training']
    f=json.loads((HERE/'extreme-add-coverage/packed-freeze.json').read_text());o=json.loads((HERE/'extreme-add-coverage/outcome.json').read_text())
    with ZipFile(HERE/'extreme-add-coverage/feature-evidence.zip') as z:
        for i,(form,y) in enumerate(zip(f['formulas'],o['packed_labels'],strict=True)):
            rows.append(dict(formula=form,label=y,semantic=semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate'])))
    if [r['formula'] for r in rows]!=prior['training_formulas']:raise ValueError('Training row identity mismatch')
    x=np.asarray([r['semantic'] for r in rows]);y=np.asarray([r['label'] for r in rows]);params=base['residual'].get_params();params['min_samples_leaf']=1
    model=dict(base,residual=ExtraTreesRegressor(**params).fit(x,y-np.maximum(0,base['positive'].predict(x))))
    joblib.dump(model,OUT/'models.joblib',compress=3);saved=joblib.load(OUT/'models.joblib')
    if not np.array_equal(saved['positive'].predict(x),base['positive'].predict(x)):raise ValueError('Linear base changed')
    old={k:joblib.load(HERE/p) for k,p in [('reverse_subtraction','prelut-fresh-validation/models.joblib'),('expanded_arithmetic','xxhash-coverage-expansion/models.joblib')]};addition=joblib.load(HERE/'chained-add-coverage/models.joblib')
    results={};failures=[]
    for panel,r in prior['results'].items():
        f=json.loads((HERE/panel/'packed-freeze.json').read_text());labels=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels']
        if set(f['formulas'])&set(prior['training_formulas']):raise ValueError('Training overlap')
        seq=dict(r['responses']);seq['coverage_reference']=seq.pop('candidate')
        seq['candidate']=[candidate_response(old,addition,saved,s,v,w) for s,v,w in zip(f['formulas'],f['features'],r['semantic_features'],strict=True)]
        if seq['candidate']!=[candidate_response(old,addition,model,s,v,w) for s,v,w in zip(f['formulas'],f['features'],r['semantic_features'],strict=True)]:raise ValueError('Saved model replay mismatch')
        overall={k:score(v,labels) for k,v in seq.items()};bad=[];compared={}
        refs=['reference','semantic_reference','coverage_reference']
        for ref in refs:
            if overall[ref].get('indices',[])!=overall['candidate'].get('indices',[]):bad.append(f'{ref}:coverage_changed')
        for name,g in r['comparisons'].items():
            idx=g['indices'];m={k:score([v[i] for i in idx],[labels[i] for i in idx]) for k,v in seq.items()};compared[name]=dict(indices=idx,metrics=m)
            for ref in refs:bad.extend(f'{ref}:{name}:{k}' for k,v in m[ref]['metrics'].items() if m['candidate']['metrics'].get(k,float('inf'))>v+1e-12)
        failures.extend(f'{panel}:{v}' for v in bad);results[panel]=dict(overall=overall,comparisons=compared,responses=seq,regressions=bad)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),fit_count=1,parameters=params,results=results,regressions=failures,passed_gate=not failures,production_promotion=False))
    for p,r in results.items():print(p,{k:v['metrics'].get('mae') for k,v in r['overall'].items()},r['regressions'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
