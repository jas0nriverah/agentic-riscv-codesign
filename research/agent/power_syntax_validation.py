"""Sixteen explicitly training-only extreme-constant measurements."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import joblib
import prelut_router_validation as extraction
import re
from zipfile import ZipFile
from prelut_compact_features import features
from commuted_add_router import infer_commuted,commuted_covered
from chained_add_router import infer_targeted
from prelut_learned_router import score
from shift_coverage import normalized

HERE=Path(__file__).resolve().parent;OUT=HERE/'power-syntax-validation';WORK=HERE.parents[1]/'generated/power-syntax-validation'
TRAIN=HERE/'chained-add-coverage'

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')

def check():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['driver_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    return plan

def prepare():
    constants=[-2147483648,-1073741824]
    patterns=[p for shift in [3,9,18,27] for p in [f'add(slli(in1,{shift}),addi(in0,{{}}))',f'add(addi(in1,{{}}),slli(in0,{shift}))']]
    forms=[p.format(k) for p in patterns for k in constants]
    reserved=[]
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for item in v:collect(item)
        elif isinstance(v,dict):
            for item in v.values():collect(item)
    for p in sorted((HERE.parents[1]/'results').rglob('*.json'))+sorted(HERE.rglob('*.json')):
        if OUT in p.parents:continue
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    if len(set(map(normalized,forms+reserved)))!=16 or any(normalized(f) in history for f in forms+reserved):raise ValueError('Prescribed boundary panel not fresh; no replacement')
    paths=['chained-add-coverage/'+n for n in ['plan.json','models.joblib','fit-outcome.json','targeted-replay.json']]
    paths+=['power-exact-specialist/model.json','power_exact_specialist.py','syntax_validation_predictions.py','residual-resolution/models.joblib','residual-resolution/outcome.json','mapped-training-targets/outcome.json','extreme-add-coverage/plan.json','lz4-validation/audit.json','commuted_add_router.py','chained_add_router.py','prelut_domain_router.py','prelut_selective_inference.py','prelut_compact_features.py','prelut_graph_features.py','prelut_learned_router.py','prelut-fresh-validation/models.joblib','xxhash-coverage-expansion/models.joblib','prelut-development-corpus/outcome.json','heatshrink_baseline.py','audit_selective_router.py']
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(test=forms,role="validation_only",reserved_validation=reserved,constants=constants,patterns=patterns,history_sha256=sha256("\n".join(sorted(history)).encode()).hexdigest(),source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},
        implementation_sha256=sha256(Path(extraction.__file__).read_bytes()).hexdigest(),driver_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        compute=dict(planned_followup_fits=0,fits_during_measurement=0,partial_synthesis=16,full_measurements=16,workers=1),
        gate='Unchanged predicted-case coverage; no worse common-case MAE, four template MAEs, both pooled and template tails, and all six pooled/template budget counts. Report abstentions separately. No automatic promotion.',
        scope='Sixteen syntactically new operand-order/input-renaming variants of previously measured computations; semantic duplicates intentionally retained for synthesis robustness. Not independent circuit transfer. Freeze current112-row reference and exact-specialist predictions before labels. No fitting or training inclusion. Legacy router scores are archive checks only; exact-predictions.json is authoritative for comparison. Original reserved16 remains untouched. No application-transfer or low-shift extrapolation claim.'))

def freeze():
    plan=check();extraction.OUT=OUT;extraction.WORK=WORK;extraction.freeze()
    f=json.loads((OUT/'packed-freeze.json').read_text())
    old={k:joblib.load(OUT/(k+'.joblib')) for k in ['reverse_subtraction','expanded_arithmetic']}
    with (OUT/'addition.joblib').open('xb') as dest:dest.write((TRAIN/'models.joblib').read_bytes())
    addition=joblib.load(OUT/'addition.joblib')
    responses={name:[fn(old,addition,s,v) for s,v in zip(f['formulas'],f['features'],strict=True)] for name,fn in [('reference',infer_targeted),('candidate',infer_commuted)]}
    save('targeted-freeze.json',dict(responses=responses,source_sha256={n:sha256((OUT/n).read_bytes()).hexdigest() for n in ['plan.json','packed-freeze.json','addition.joblib']},
         scope='Predictions and abstentions frozen before labels; no substitution with numerical harness reference.'))

def measure():
    check()
    freeze=json.loads((OUT/'targeted-freeze.json').read_text())
    for n,h in freeze['source_sha256'].items():
        if sha256((OUT/n).read_bytes()).hexdigest()!=h:raise ValueError('Prediction freeze changed')
    extraction.OUT=OUT;extraction.WORK=WORK;extraction.measure()

def audit():
    plan=check()
    f=json.loads((OUT/'packed-freeze.json').read_text());o=json.loads((OUT/'outcome.json').read_text());target=json.loads((OUT/'targeted-freeze.json').read_text());y=o['packed_labels']
    if f['formulas']!=plan['test']:raise ValueError('Panel identity changed')
    for n,h in target['source_sha256'].items():
        if sha256((OUT/n).read_bytes()).hexdigest()!=h:raise ValueError('Target source changed')
    if sha256((OUT/'packed-freeze.json').read_bytes()).hexdigest()!=o['freeze_sha256']:raise ValueError('Measurement freeze changed')
    for n,h in f['source_sha256'].items():
        if sha256((OUT/n).read_bytes()).hexdigest()!=h:raise ValueError('Feature source changed')
    if len(y)!=16 or len(f['features'])!=16:raise ValueError('Incomplete panel')
    with ZipFile(OUT/'packing-evidence.zip') as packed,ZipFile(OUT/'feature-evidence.zip') as pre,ZipFile(OUT/'test-evidence.zip') as full:
        for i,label in enumerate(y):
            cells=json.loads(packed.read(f'test/labels/{i}/packed.json'))['modules']['top']['cells']
            logged=int(re.search(r'ICESTORM_LC:\s+(\d+)/',packed.read(f'test/labels/{i}/pack.log').decode()).group(1))
            if sum(c['type']=='ICESTORM_LC' for c in cells.values())!=label or logged!=label:raise ValueError('Label mismatch')
            if pre.read(f'{i}/candidate.v')!=full.read(f'labels/{i}/candidate.v'):raise ValueError('RTL mismatch')
            if features(json.loads(pre.read(f'{i}/gates.json'))['modules']['candidate'])[:8]!=f['features'][i]:raise ValueError('Feature mismatch')
    old={k:joblib.load(OUT/(k+'.joblib')) for k in ['reverse_subtraction','expanded_arithmetic']};model=joblib.load(OUT/'addition.joblib')
    candidate=[infer_commuted(old,model,s,v) for s,v in zip(f['formulas'],f['features'],strict=True)]
    if candidate!=target['responses']['candidate']:raise ValueError('Target replay differs')
    reference=[infer_targeted(old,model,s,v,64) for s,v in zip(f['formulas'],f['features'],strict=True)]
    if reference!=target['responses']['reference']:raise ValueError('Reference replay differs')
    b=score(reference,y);a=score(candidate,y);common=sorted(set(b.get('indices',[]))&set(a.get('indices',[])))
    def metrics(seq,indices):return score([seq[i] for i in indices],[y[i] for i in indices])
    matched=dict(reference=metrics(reference,common),candidate=metrics(candidate,common));failures=[]
    if b.get('indices',[])!=a.get('indices',[]):failures.append('coverage_changed')
    failures.extend(k for k,v in matched['reference']['metrics'].items() if matched['candidate']['metrics'][k]>v+1e-12)
    groups={}
    for g in range(4):
        idx=[i for i in common if i//4==g];before=metrics(reference,idx);after=metrics(candidate,idx)
        groups[str(g)]=dict(indices=idx,reference=before,candidate=after)
        failures.extend(f'template{g}:{k}' for k,v in before['metrics'].items() if after['metrics'][k]>v+1e-12)
    result=dict(reference=b,candidate=a,common_indices=common,matched=matched,groups=groups,regressions=failures,passed_all_endpoints=not failures,
        rtl_checks=o['rtl_checks'],archives_and_models_verified=True,targeted_freeze_sha256=sha256((OUT/'targeted-freeze.json').read_bytes()).hexdigest(),
        scope=plan['scope'],production_promotion=False)
    save('audit.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','measure','audit']);a=p.parse_args();globals()[a.stage]()
