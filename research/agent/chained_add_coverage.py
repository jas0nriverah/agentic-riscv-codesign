"""Sixteen new chained-add training labels and a fixed two-fit revision."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import prelut_router_validation as extraction
from prelut_domain_router import infer_routed
from prelut_learned_router import score,PANELS
from shift_coverage import normalized

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
OUT=HERE/'chained-add-coverage';WORK=ROOT/'generated/chained-add-coverage'

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')

def prepare():
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for item in v:collect(item)
        elif isinstance(v,dict):
            for item in v.values():collect(item)
    for p in sorted((ROOT/'results').rglob('*.json'))+sorted(HERE.rglob('*.json')):
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    constants=[273,-273,65519,1048559]
    patterns=['add(in0,addi(in1,{}))']+[f'add(slli(in0,{s}),addi(in1,{{}}))' for s in [3,9,17]]
    train=[p.format(k) for p in patterns for k in constants]
    testpatterns=['add(in0,addi(in1,{}))']+[f'add(slli(in0,{s}),addi(in1,{{}}))' for s in [5,13,21]]
    reserved=[p.format(k) for p in testpatterns for k in [545,-545,131039,2097119]]
    if len({normalized(f) for f in train+reserved})!=32 or any(normalized(f) in history for f in train+reserved):raise ValueError('Prescribed formula not new; no replacement')
    paths=['prelut-development-corpus/outcome.json','prelut-fresh-validation/models.joblib','xxhash-coverage-expansion/models.joblib','xxhash-application/coverage.json','xxhash-application/packed-freeze.json','xxhash-application/outcome.json','prelut-positive-comparison/plan.json','prelut-residual-comparison/plan.json','prelut_domain_router.py','prelut_selective_inference.py','prelut_compact_features.py','prelut_graph_features.py','heatshrink_baseline.py']
    paths += [f'{panel}/{name}.json' for panel in PANELS for name in ['packed-freeze','outcome']]
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(test=train,role='All16 measurements are training, not validation',reserved_validation=reserved,
        training_rows=96,compute=dict(fits=2,partial_synthesis=16,full_measurements=16,workers=1),
        source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},
        implementation_sha256=sha256(Path(extraction.__file__).read_bytes()).hexdigest(),driver_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        fit_rule='Same positive Ridge plus64-tree residual settings as expanded expert, using original80 training rows plus16 new additions. No tuning. Original reverse-subtraction expert and structural routing fixed.',
        gate='Compare common predicted cases, all synthetic subgroups, both tails and all six budget counts; require unchanged coverage and no worse errors on every consumed panel before spending reserved validation labels.',
        scope='Targeted training expansion; consumed diagnostic panels never added to fitting. Reserved circuits remain unmeasured unless consumed gate passes.'))

def check():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['driver_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    return plan

def freeze():
    check();extraction.OUT=OUT;extraction.WORK=WORK;extraction.freeze()

def measure():
    check();extraction.OUT=OUT;extraction.WORK=WORK;extraction.measure()

def fit():
    plan=check();f=json.loads((OUT/'packed-freeze.json').read_text());o=json.loads((OUT/'outcome.json').read_text())
    if sha256((OUT/'packed-freeze.json').read_bytes()).hexdigest()!=o['freeze_sha256']:raise ValueError('Training freeze changed')
    rows=json.loads((HERE/'prelut-development-corpus/outcome.json').read_text())['rows']
    app=json.loads((HERE/'xxhash-application/packed-freeze.json').read_text());labels=json.loads((HERE/'xxhash-application/outcome.json').read_text())['packed_labels']
    lookup={r['formula']:r['features'] for r in json.loads((HERE/'xxhash-application/coverage.json').read_text())['rows']}
    forms=[r['formula'] for r in rows]+app['formulas']+f['formulas']
    x=np.asarray([r['compact'][:8] for r in rows]+[lookup[s] for s in app['formulas']]+f['features']);y=np.asarray([r['label'] for r in rows]+labels+o['packed_labels'])
    if len(x)!=96 or set(forms)&set(plan['reserved_validation']):raise ValueError('Training identity invalid')
    for panel in PANELS:
        q=json.loads((HERE/panel/'packed-freeze.json').read_text())
        if set(forms)&set(q['formulas']):raise ValueError('Consumed evaluation used for fitting')
    positive=make_pipeline(StandardScaler(),Ridge(**json.loads((HERE/'prelut-positive-comparison/plan.json').read_text())['parameters'])).fit(x,y)
    residual=ExtraTreesRegressor(**json.loads((HERE/'prelut-residual-comparison/plan.json').read_text())['parameters']).fit(x,y-np.maximum(0,positive.predict(x)))
    model=dict(positive=positive,residual=residual,low=x.min(0),high=x.max(0))
    joblib.dump(model,OUT/'models.joblib',compress=3);model=joblib.load(OUT/'models.joblib')
    old={'reverse_subtraction':joblib.load(HERE/'prelut-fresh-validation/models.joblib'),'expanded_arithmetic':joblib.load(HERE/'xxhash-coverage-expansion/models.joblib')}
    new=dict(old,expanded_arithmetic=model);results={};all_failures=[]
    for panel in PANELS:
        q=json.loads((HERE/panel/'packed-freeze.json').read_text());labels=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels']
        responses={name:[infer_routed(m,formula,v,64) for formula,v in zip(q['formulas'],q['features'],strict=True)] for name,m in [('reference',old),('candidate',new)]}
        before=score(responses['reference'],labels);after=score(responses['candidate'],labels)
        common=[i for i in range(len(labels)) if responses['reference'][i]['status']==responses['candidate'][i]['status']=='estimate_only']
        matched={name:score([seq[i] for i in common],[labels[i] for i in common]) for name,seq in responses.items()}
        failures=[]
        if before.get('indices',[])!=after.get('indices',[]):failures.append('changed_coverage')
        failures += [k for k,v in matched['reference']['metrics'].items() if matched['candidate']['metrics'][k]>v+1e-12]
        groups={}
        if panel!='xxhash-coverage-expansion':
            for g in range(4):
                idx=[i for i in common if i//4==g]
                m={name:score([seq[i] for i in idx],[labels[i] for i in idx]) for name,seq in responses.items()};groups[str(g)]=m
                failures += [f'template{g}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12]
        all_failures.extend(f'{panel}:{v}' for v in failures)
        results[panel]=dict(reference=before,candidate=after,common_indices=common,matched=matched,groups=groups,regressions=failures,responses=responses)
    save('fit-outcome.json',dict(training_formulas=forms,fit_count=2,models_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),training_measurements_sha256=sha256((OUT/'outcome.json').read_bytes()).hexdigest(),results=results,regressions=all_failures,
        reserved_validation_authorized_by_gate=not all_failures,scope='Consumed development gate, not fresh validation or promotion.'))
    for p,r in results.items():print(p,r['matched']['reference']['metrics'].get('mae'),r['matched']['candidate']['metrics'].get('mae'),r['regressions'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','measure','fit']);a=p.parse_args();globals()[a.stage]()
