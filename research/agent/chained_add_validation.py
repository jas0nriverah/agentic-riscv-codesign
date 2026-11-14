"""Fresh reserved synthetic validation of the immutable targeted-addition expert."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import joblib
import prelut_router_validation as extraction
import audit_selective_router as base_audit
from chained_add_router import infer_targeted
from prelut_learned_router import score
from shift_coverage import normalized

HERE=Path(__file__).resolve().parent;OUT=HERE/'chained-add-validation';WORK=HERE.parents[1]/'generated/chained-add-validation'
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
    previous=json.loads((TRAIN/'plan.json').read_text());forms=previous['reserved_validation']
    training=json.loads((TRAIN/'fit-outcome.json').read_text())['training_formulas']
    replay=json.loads((TRAIN/'targeted-replay.json').read_text())
    if not replay['ready_for_frozen_fresh_validation'] or replay['regressions']:raise ValueError('Consumed gate failed')
    if len(set(map(normalized,forms)))!=16 or set(map(normalized,forms))&set(map(normalized,training)):raise ValueError('Reserved identity changed')
    paths=['chained-add-coverage/'+n for n in ['plan.json','models.joblib','fit-outcome.json','targeted-replay.json']]
    paths+=['chained_add_router.py','prelut_domain_router.py','prelut_selective_inference.py','prelut_compact_features.py','prelut_graph_features.py','prelut_learned_router.py','prelut-fresh-validation/models.joblib','xxhash-coverage-expansion/models.joblib','prelut-development-corpus/outcome.json','heatshrink_baseline.py','audit_selective_router.py']
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(test=forms,source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},
        implementation_sha256=sha256(Path(extraction.__file__).read_bytes()).hexdigest(),driver_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        compute=dict(fits=0,partial_synthesis=16,full_measurements=16,workers=1),
        gate='Unchanged predicted-case coverage; no worse common-case MAE, all four template MAEs, both pooled and template tails, and all six pooled/template budget counts. Report abstentions separately. No automatic promotion.',
        scope='Reserved synthetic transfer with new constants and shifts; not independent application or CPU performance. No fitting or tuning after labels.'))

def freeze():
    plan=check();extraction.OUT=OUT;extraction.WORK=WORK;extraction.freeze()
    f=json.loads((OUT/'packed-freeze.json').read_text())
    old={k:joblib.load(OUT/(k+'.joblib')) for k in ['reverse_subtraction','expanded_arithmetic']}
    with (OUT/'addition.joblib').open('xb') as dest:dest.write((TRAIN/'models.joblib').read_bytes())
    addition=joblib.load(OUT/'addition.joblib')
    responses=[infer_targeted(old,addition,s,v) for s,v in zip(f['formulas'],f['features'],strict=True)]
    save('targeted-freeze.json',dict(responses=responses,source_sha256={n:sha256((OUT/n).read_bytes()).hexdigest() for n in ['plan.json','packed-freeze.json','addition.joblib']},
         scope='Predictions and abstentions frozen before labels; no substitution with numerical harness reference.'))

def measure():
    check()
    freeze=json.loads((OUT/'targeted-freeze.json').read_text())
    for n,h in freeze['source_sha256'].items():
        if sha256((OUT/n).read_bytes()).hexdigest()!=h:raise ValueError('Prediction freeze changed')
    extraction.OUT=OUT;extraction.WORK=WORK;extraction.measure()

def audit():
    plan=check();base_audit.OUT=OUT;base=base_audit.audit()
    f=json.loads((OUT/'packed-freeze.json').read_text());o=json.loads((OUT/'outcome.json').read_text());target=json.loads((OUT/'targeted-freeze.json').read_text());y=o['packed_labels']
    if f['formulas']!=plan['test']:raise ValueError('Panel identity changed')
    for n,h in target['source_sha256'].items():
        if sha256((OUT/n).read_bytes()).hexdigest()!=h:raise ValueError('Target source changed')
    old={k:joblib.load(OUT/(k+'.joblib')) for k in ['reverse_subtraction','expanded_arithmetic']};model=joblib.load(OUT/'addition.joblib')
    candidate=[infer_targeted(old,model,s,v) for s,v in zip(f['formulas'],f['features'],strict=True)]
    if candidate!=target['responses']:raise ValueError('Target replay differs')
    reference=json.loads((OUT/'selective-freeze.json').read_text())['responses']['routed']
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
        rtl_checks=base['rtl_checks'],archives_and_models_verified=True,targeted_freeze_sha256=sha256((OUT/'targeted-freeze.json').read_bytes()).hexdigest(),
        scope=plan['scope'],production_promotion=False)
    save('audit.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','measure','audit']);a=p.parse_args();globals()[a.stage]()
