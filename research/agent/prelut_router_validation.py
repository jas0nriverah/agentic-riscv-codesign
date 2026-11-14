"""Fresh parameter-transfer test of fixed pre-LUT models and acquisition rules."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import time
from zipfile import ZipFile,ZIP_DEFLATED
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from isaforge.rtl import generate_rtl
from prelut_compact_features import features
from prelut_grouped_comparison import PARAMETERS
from prelut_domain_router import infer_routed
from prelut_selective_inference import infer

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
OUT=HERE/'prelut-router-validation';WORK=ROOT/'generated/prelut-router-validation'
DATA=HERE/'prelut-development-corpus/outcome.json'

def save(name,value):
    with (OUT/name).open('x') as f:json.dump(value,f,indent=2)

def prepare():
    from shift_coverage import normalized
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for item in v:collect(item)
        elif isinstance(v,dict):
            for item in v.values():collect(item)
    for path in sorted((ROOT/'results').rglob('*.json'))+sorted(HERE.rglob('*.json')):
        if OUT in path.parents:continue
        try:collect(json.loads(path.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['sub(addi(0,{}),slli(in0,3))','mul(xor(srli(in0,11),in0),addi(in1,{}))','add(slli(in0,9),addi(in1,{}))','xor(sub(addi(0,{}),in0),slli(in1,2))']
    constants=[257,-257,65535,1048575];forms=[p.format(k) for p in patterns for k in constants]
    if any(normalized(f) in history for f in forms):raise ValueError('Prescribed panel not fresh; no silent replacement')
    OUT.mkdir(exist_ok=True)
    sources=[HERE/'prelut-fresh-validation/models.joblib',DATA,HERE/'prelut-positive-comparison/plan.json',HERE/'prelut_grouped_comparison.py',HERE/'prelut_graph_features.py',HERE/'prelut-residual-comparison/plan.json',HERE/'prelut_compact_features.py',HERE/'prelut_domain_router.py',HERE/'prelut_selective_inference.py',HERE/'xxhash-coverage-expansion/models.joblib']
    save('plan.json',dict(test=forms,constants=constants,patterns=patterns,source_sha256={str(p.relative_to(HERE)):sha256(p.read_bytes()).hexdigest() for p in sources},
        implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),
        history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        compute=dict(fits=0,partial_synthesis=16,validation_synthesis_pack=16,workers=1,policy_measurements=4),
        scope='Fresh mixed synthetic compositions for frozen selective router, no fits or application-transfer claim. All16 labels collected for auditing; four-label acquisition effects are retrospective reveal of prospectively frozen selections.',
        gate='Report coverage and abstentions for each expert and router. Compare errors only on common predicted rows, plus resolved errors after four frozen measurements and unresolved counts. Never count abstentions as correct. No rounding or automatic promotion.'))

def freeze():
    plan=json.loads((OUT/'plan.json').read_text())
    for name,h in plan['source_sha256'].items():
        if sha256((HERE/name).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Implementation changed')
    corpus=json.loads(DATA.read_text());rows=corpus['rows'];x=np.asarray([r['compact'][:8] for r in rows]);y=np.asarray([r['label'] for r in rows])
    binary=Path(shutil.which('yosys')).resolve()
    if sha256(binary.read_bytes()).hexdigest()!=corpus['binary_sha256']:raise ValueError('Yosys changed')
    WORK.mkdir(parents=True,exist_ok=True);queries=[];started=time.monotonic()
    with ZipFile(OUT/'feature-evidence.zip','x',ZIP_DEFLATED) as evidence:
        for i,formula in enumerate(plan['test']):
            folder=WORK/'features'/str(i);folder.mkdir(parents=True,exist_ok=True)
            (folder/'candidate.v').write_text(generate_rtl(formula))
            (folder/'probe.ys').write_text('read_verilog candidate.v\nsynth_ice40 -top candidate -run begin:map_ffs\nselect candidate\nwrite_json -selected gates.json\n')
            r=subprocess.run([str(binary),'-Q','-T','-s','probe.ys'],cwd=folder,capture_output=True,text=True,timeout=15)
            (folder/'probe.log').write_text(r.stdout+r.stderr)
            if r.returncode:raise RuntimeError(r.stderr)
            queries.append(features(json.loads((folder/'gates.json').read_text())['modules']['candidate'])[:8])
            for name in ['candidate.v','probe.ys','probe.log','gates.json']:evidence.write(folder/name,f'{i}/{name}')
    q=np.asarray(queries)
    models={}
    for key,source in [('reverse_subtraction',HERE/'prelut-fresh-validation/models.joblib'),('expanded_arithmetic',HERE/'xxhash-coverage-expansion/models.joblib')]:
        models[key]=joblib.load(source)
        with (OUT/(key+'.joblib')).open('xb') as f:f.write(source.read_bytes())
    responses={key:[infer(model,v,64) for v in queries] for key,model in models.items()}
    responses['routed']=[infer_routed(models,form,v,64) for form,v in zip(plan['test'],queries,strict=True)]
    policies={}
    for key,seq in responses.items():
        abstained=[i for i,r in enumerate(seq) if r['status']=='requires_measurement']
        selected=sorted(abstained,key=lambda i:sha256(plan['test'][i].encode()).hexdigest())[:4]
        policies[key]=[plan['test'][i] for i in selected]
    save('selective-freeze.json',dict(responses=responses,policies=policies))
    # Legacy numeric reference only for the measurement harness; selective
    # outcomes are evaluated separately, never replaced with zero predictions.
    save('packed-freeze.json',dict(formulas=plan['test'],features=queries,predictions={'control':models['reverse_subtraction']['forest'].predict(q).tolist()},seconds=time.monotonic()-started,
        source_sha256={name:sha256((OUT/name).read_bytes()).hexdigest() for name in ['plan.json','selective-freeze.json','reverse_subtraction.joblib','expanded_arithmetic.joblib','feature-evidence.zip']}))

def measure():
    import heatshrink_baseline as native
    native.OUT=OUT;native.WORK=WORK
    native.measure()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','measure']);a=p.parse_args();{'prepare':prepare,'freeze':freeze,'measure':measure}[a.stage]()
