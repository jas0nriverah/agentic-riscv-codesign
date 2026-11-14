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
from disagreement_priority import select as disagreement
from budget_priority import select as boundary

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
OUT=HERE/'prelut-fresh-validation';WORK=ROOT/'generated/prelut-fresh-validation'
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
    patterns=json.loads((HERE/'reverse-sub-coverage/plan.json').read_text())['patterns']
    constants=[511,1023,-512,-1024];forms=[p.format(k) for p in patterns for k in constants]
    if any(normalized(f) in history for f in forms):raise ValueError('Prescribed panel not fresh; no silent replacement')
    OUT.mkdir(exist_ok=True)
    sources=[DATA,HERE/'prelut-positive-comparison/plan.json',HERE/'prelut_grouped_comparison.py',HERE/'prelut_graph_features.py',HERE/'prelut-residual-comparison/plan.json',HERE/'prelut_compact_features.py',HERE/'disagreement_priority.py',HERE/'budget_priority.py']
    save('plan.json',dict(test=forms,constants=constants,patterns=patterns,source_sha256={str(p.relative_to(HERE)):sha256(p.read_bytes()).hexdigest() for p in sources},
        implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),
        history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        compute=dict(fits=3,partial_synthesis=16,validation_synthesis_pack=16,workers=1,policy_measurements=4),
        scope='Fresh constants in four related forms, not independent application transfer. All16 labels collected for auditing; four-label acquisition effects are retrospective reveal of prospectively frozen selections.',
        gate='Compare supported residual against both count forest and supported positive on all pooled/subgroup/tail/cap errors. Preserve raw continuous predictions; no rounding. Freeze policies before labels.'))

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
    forest=ExtraTreesRegressor(**PARAMETERS).fit(x,y)
    params=json.loads((HERE/'prelut-positive-comparison/plan.json').read_text())['parameters']
    positive=make_pipeline(StandardScaler(),Ridge(**params)).fit(x,y)
    residual_params=json.loads((HERE/'prelut-residual-comparison/plan.json').read_text())['parameters']
    residual=ExtraTreesRegressor(**residual_params).fit(x,y-np.maximum(0,positive.predict(x)))
    raw=np.maximum(0,positive.predict(q));outside=np.any((q<x.min(0))|(q>x.max(0)),axis=1);fp=forest.predict(q)
    predictions=dict(forest=fp.tolist(),supported_positive=np.where(outside,fp,raw).tolist(),supported_residual=np.where(outside,fp,np.maximum(0,raw+residual.predict(q))).tolist())
    joblib.dump(dict(forest=forest,positive=positive,residual=residual,low=x.min(0),high=x.max(0)),OUT/'models.joblib',compress=3)
    candidates=[dict(formula=f,predictions={a:p[i] for a,p in predictions.items()}) for i,f in enumerate(plan['test'])]
    save('policies.json',dict(disagreement=disagreement(candidates,k=4),boundary=boundary([dict(formula=c['formula'],prediction=c['predictions']['supported_residual']) for c in candidates],k=4)))
    save('packed-freeze.json',dict(formulas=plan['test'],predictions=predictions,features=queries,outside_training_range=outside.tolist(),seconds=time.monotonic()-started,
        source_sha256={name:sha256((OUT/name).read_bytes()).hexdigest() for name in ['plan.json','policies.json','models.joblib','feature-evidence.zip']}))

def measure():
    import packed_validation as native
    native.trial.OUT=OUT;native.trial.WORK=WORK
    native.measure()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','measure']);a=p.parse_args();{'prepare':prepare,'freeze':freeze,'measure':measure}[a.stage]()
