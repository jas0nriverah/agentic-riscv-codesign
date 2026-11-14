"""Fixed semantic model coverage expansion; preserve both prior references."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from lut_semantics import semantic_counts
from prelut_compact_features import features
from chained_add_router import covered
from commuted_add_router import commuted_covered,infer_commuted
from prelut_selective_inference import infer
from prelut_learned_router import score
from isaforge.rtl import generate_rtl

HERE=Path(__file__).resolve().parent;OUT=HERE/'extreme-add-model'
PANELS=['prelut-fresh-validation','prelut-composition-validation','prelut-router-validation','xxhash-coverage-expansion','chained-add-validation','lz4-validation','commuted-add-boundary']

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')

def targeted(formula):return covered(formula) or commuted_covered(formula)

def candidate_response(old,addition,new,formula,raw,semantic):
    if not targeted(formula):return infer_commuted(old,addition,formula,raw)
    return dict(infer(new,semantic,64),expert='semantic_addition')

def prepare():
    paths=['semantic-add-comparison/outcome.json','extreme-add-coverage/plan.json','extreme-add-coverage/packed-freeze.json','extreme-add-coverage/outcome.json','extreme-add-coverage/audit.json','extreme-add-coverage/feature-evidence.zip','lut-semantic-diagnosis/outcome.json','lut_semantics.py','prelut_compact_features.py','commuted_add_router.py','chained_add_router.py','prelut_selective_inference.py','prelut_domain_router.py','prelut_learned_router.py','prelut-positive-comparison/plan.json','prelut-residual-comparison/plan.json','chained-add-coverage/models.joblib','prelut-fresh-validation/models.joblib','xxhash-coverage-expansion/models.joblib','xxhash-application/coverage.json','xxhash-application/feature-evidence.zip']
    for panel in PANELS:
        paths.extend(f'{panel}/{n}.json' for n in ['packed-freeze','outcome'])
        if panel!='xxhash-coverage-expansion':paths.append(f'{panel}/feature-evidence.zip')
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        fits=2,workers=1,new_labels=0,training_rows=112,rule='Same positive Ridge and64-tree residual hyperparameters, syntax domain and semantic features. Add16 declared training rows to original96; preserve raw96 and semantic96 baselines. Outside domain retain original raw-feature experts. No tuning.',
        scope='Post-hoc feature hypothesis evaluated on consumed panels; no independent gain claim. Preserve per-panel support, subgroup means, both tails and all cap error counts. No fresh synthesis unless all endpoints warrant it.'))

def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Implementation changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    corpus=json.loads((HERE/'lut-semantic-diagnosis/outcome.json').read_text());rows=[r for r in corpus['rows'] if r['role']=='training']
    if len(rows)!=96:raise ValueError('Training identity changed')
    extra=HERE/'extreme-add-coverage';f=json.loads((extra/'packed-freeze.json').read_text());o=json.loads((extra/'outcome.json').read_text());audit=json.loads((extra/'audit.json').read_text())
    if not audit['archives_and_models_verified']:raise ValueError('Training archive audit absent')
    with ZipFile(extra/'feature-evidence.zip') as z:
        for i,(form,v,label) in enumerate(zip(f['formulas'],f['features'],o['packed_labels'],strict=True)):
            m=json.loads(z.read(f'{i}/gates.json'))['modules']['candidate']
            if features(m)[:8]!=v or z.read(f'{i}/candidate.v')!=generate_rtl(form).encode():raise ValueError('Extra feature identity mismatch')
            rows.append(dict(formula=form,label=label,semantic=semantic_counts(m)))
    if len(rows)!=112 or len({r['formula'] for r in rows})!=112:raise ValueError('Training rows mismatch')
    reserved=json.loads((extra/'plan.json').read_text())['reserved_validation']
    if {r['formula'] for r in rows}&set(reserved):raise ValueError('Reserved validation leaked')
    semantic_reference=json.loads((HERE/'semantic-add-comparison/outcome.json').read_text())['results']
    train={r['formula'] for r in rows};x=np.asarray([r['semantic'] for r in rows]);y=np.asarray([r['label'] for r in rows])
    for panel in PANELS:
        if train&set(json.loads((HERE/panel/'packed-freeze.json').read_text())['formulas']):raise ValueError('Evaluation training overlap')
    positive=make_pipeline(StandardScaler(),Ridge(**json.loads((HERE/'prelut-positive-comparison/plan.json').read_text())['parameters'])).fit(x,y)
    residual=ExtraTreesRegressor(**json.loads((HERE/'prelut-residual-comparison/plan.json').read_text())['parameters']).fit(x,y-np.maximum(0,positive.predict(x)))
    new=dict(positive=positive,residual=residual,low=x.min(0),high=x.max(0));joblib.dump(new,OUT/'models.joblib',compress=3);saved=joblib.load(OUT/'models.joblib')
    old={k:joblib.load(HERE/p) for k,p in [('reverse_subtraction','prelut-fresh-validation/models.joblib'),('expanded_arithmetic','xxhash-coverage-expansion/models.joblib')]};addition=joblib.load(HERE/'chained-add-coverage/models.joblib')
    app_lookup={r['formula']:i for i,r in enumerate(json.loads((HERE/'xxhash-application/coverage.json').read_text())['rows'])}
    results={};all_failures=[]
    for panel in PANELS:
        f=json.loads((HERE/panel/'packed-freeze.json').read_text());labels=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];vectors=[]
        archive=HERE/('xxhash-application/feature-evidence.zip' if panel=='xxhash-coverage-expansion' else panel+'/feature-evidence.zip')
        with ZipFile(archive) as z:
            for i,(formula,v) in enumerate(zip(f['formulas'],f['features'],strict=True)):
                j=app_lookup[formula] if panel=='xxhash-coverage-expansion' else i
                if z.read(f'{j}/candidate.v')!=generate_rtl(formula).encode():raise ValueError('RTL identity mismatch')
                module=json.loads(z.read(f'{j}/gates.json'))['modules']['candidate']
                if features(module)[:8]!=v:raise ValueError('Feature replay mismatch')
                vectors.append(semantic_counts(module))
        seq={'reference':[infer_commuted(old,addition,s,v) for s,v in zip(f['formulas'],f['features'],strict=True)],'candidate':[candidate_response(old,addition,saved,s,v,w) for s,v,w in zip(f['formulas'],f['features'],vectors,strict=True)]}
        seq['semantic_reference']=semantic_reference[panel]['responses']['candidate']
        if seq['candidate']!=[candidate_response(old,addition,new,s,v,w) for s,v,w in zip(f['formulas'],f['features'],vectors,strict=True)]:raise ValueError('Saved model replay mismatch')
        overall={k:score(v,labels) for k,v in seq.items()};common=sorted(set(overall['reference'].get('indices',[]))&set(overall['candidate'].get('indices',[])))
        groups={'pooled':common}
        if panel=='lz4-validation':groups.update({name:[i for i in common if targeted(f['formulas'][i])==yes] for name,yes in [('targeted',True),('other',False)]})
        elif panel=='xxhash-coverage-expansion':groups.update({op:[i for i in common if f['formulas'][i].split('(')[0]==op] for op in sorted({s.split('(')[0] for s in f['formulas']})})
        else:groups.update({f'template{g}':[i for i in common if i//4==g] for g in range(4)})
        compared={};failures=[]
        if overall['reference'].get('indices',[])!=overall['candidate'].get('indices',[]):failures.append('coverage_changed')
        if overall['semantic_reference'].get('indices',[])!=overall['candidate'].get('indices',[]):failures.append('semantic_reference:coverage_changed')
        for name,idx in groups.items():
            m={k:score([v[i] for i in idx],[labels[i] for i in idx]) for k,v in seq.items()};compared[name]=dict(indices=idx,metrics=m)
            for ref in ['reference','semantic_reference']:
                failures.extend(f'{ref}:{name}:{k}' for k,v in m[ref]['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        all_failures.extend(f'{panel}:{v}' for v in failures);results[panel]=dict(overall=overall,comparisons=compared,regressions=failures,semantic_features=vectors,responses=seq)
    scale=positive[0];ridge=positive[1]
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),fit_count=2,training_formulas=[r['formula'] for r in rows],raw_intercept=float(ridge.intercept_-(scale.mean_/scale.scale_)@ridge.coef_),results=results,regressions=all_failures,passed_consumed_gate=not all_failures,production_promotion=False))
    for p,r in results.items():print(p,{k:v['metrics'].get('mae') for k,v in r['comparisons']['pooled']['metrics'].items()},r['regressions'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
