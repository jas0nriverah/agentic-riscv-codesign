"""Prospective packed-target validation of the fixed equal-average candidate."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
import carry_coverage as trial
from resource_evidence import blob

HERE=Path(__file__).resolve().parent
trial.OUT=HERE/'packed-validation'; trial.WORK=trial.ROOT/'generated/packed-validation'
PATTERNS=['or(sltiu(addi(in0,{}),5),sltiu(in1,3))','sub(slli(add(in0,in1),3),addi(in1,{}))',
          'add(in0,srai(in1,{}))','andi(in0,{})']

def prepare():
    prior=json.loads((HERE/'carry-coverage/plan.json').read_text())
    history=set(trial.read('results/control-sharing-coverage-data/historical-formulas.json'))
    for p in HERE.glob('*/freeze.json'): history.update(json.loads(p.read_text()).get('formulas',[]))
    history.update(r['formula'] for r in trial.read('results/feature-comparison/rows.json'))
    forms=[]
    for i,pattern in enumerate(PATTERNS):
        values=range(1,32) if i==2 else range(371,2048,8)
        choices=[pattern.format(k) for k in values if pattern.format(k) not in history][:4]
        assert len(choices)==4; forms.extend(choices)
    trial.save('plan.json',dict(train=prior['train'],test=forms,scope='Four templates, 16 exact-new formulas; 3 fixed fits, 16 target syntheses and pack jobs, one worker'))
    with (trial.OUT/'train.json').open('xb') as f: f.write((HERE/'carry-coverage/train.json').read_bytes())

def freeze(*, expanded=False):
    trial.freeze(comparison_route=True)
    f=json.loads((trial.OUT/'freeze.json').read_text()); xs={}
    for source in json.loads(blob('research/agent/carry-baseline.json'))['sources']:
        path=source['path']; rows=json.loads(blob(path+'/candidates.json')); x=trial.predict.matrix(rows,json.loads(blob(path+'/features.json')))
        xs.update({r['formula']:v for r,v in zip(rows,x)})
    base=trial.predict.load('base'); extractor=trial.predict.runtime.FeatureExtractor(trial.WORK/'features',frozen_tool=base.frozen_tool)
    train=json.loads((HERE/'carry-coverage/plan.json').read_text())['train']
    extra,_=extractor.matrix([dict(formula=s) for s in train],workers=1); xs.update(dict(zip(train,extra)))
    labels=json.loads((HERE/'packed-baseline/outcome.json').read_text())['training']; idx=trial.predict.runtime.mapping_indices()
    model=ExtraTreesRegressor(**trial.predict.runtime.FIXED_PARAMETERS).fit(np.array([xs[r['formula']] for r in labels])[:,idx],[r['packed_logic_cells'] for r in labels])
    qx,_=extractor.matrix([dict(formula=s) for s in f['formulas']],workers=1)
    direct=model.predict(qx[:,idx]); reference=np.maximum(f['lut_predictions'],f['predictions']['routed'])
    predictions=dict(reference=reference.tolist(),direct=direct.tolist(),average=((reference+direct)/2).tolist())
    expansion=None
    if expanded:
        prior=HERE/'packed-validation'
        oldforms=json.loads((prior/'packed-freeze.json').read_text())['formulas']
        oldlabels=json.loads((prior/'outcome.json').read_text())['packed_labels']
        assert not set(oldforms)&set(f['formulas'])
        assert not set(oldforms)&{r['formula'] for r in labels}
        ex,_=extractor.matrix([dict(formula=s) for s in oldforms],workers=1)
        matrix=np.vstack([np.array([xs[r['formula']] for r in labels])[:,idx],ex[:,idx]])
        augmented=ExtraTreesRegressor(**trial.predict.runtime.FIXED_PARAMETERS).fit(matrix,[r['packed_logic_cells'] for r in labels]+oldlabels)
        pred=augmented.predict(qx[:,idx])
        predictions.update(expanded_direct=pred.tolist(),expanded_average=((reference+pred)/2).tolist())
        expansion=dict(formulas=oldforms,labels=oldlabels,role='Consumed former validation labels now used for development training',source='research/agent/packed-validation/outcome.json',source_sha256=sha256((prior/'outcome.json').read_bytes()).hexdigest())
    trial.save('packed-freeze.json',dict(formulas=f['formulas'],predictions=predictions,expansion=expansion,carry_freeze_sha256=sha256((trial.OUT/'freeze.json').read_bytes()).hexdigest()))

def measure():
    raw=(trial.OUT/'packed-freeze.json').read_bytes(); f=json.loads(raw)
    result=trial.measure('test',f['formulas']); binary=Path(shutil.which('nextpnr-ice40')).resolve()
    assert sha256(binary.read_bytes()).hexdigest()==json.loads((HERE/'qoi-packing/outcome.json').read_text())['binary_sha256']
    packed=[]
    for i in range(16):
        folder=trial.WORK/'test/labels'/str(i)
        cmd=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'ice40-netlist.json'),'--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=15); (folder/'pack.log').write_text(r.stdout+r.stderr); assert r.returncode==0
        net=json.loads((folder/'packed.json').read_text()); packed.append(Counter(c['type'] for c in net['modules']['top']['cells'].values())['ICESTORM_LC'])
    y=np.array(packed); metrics={}
    for arm,seq in f['predictions'].items():
        p=np.array(seq); e=abs(p-y)
        metrics[arm]=dict(mae=float(e.mean()),template_mae=e.reshape(4,4).mean(axis=1).tolist(),worst_under=float(max(0,max(y-p))),worst_over=float(max(0,max(p-y))),caps={c:dict(false_accept=int(sum((p<=c)&(y>c))),false_reject=int(sum((p>c)&(y<=c)))) for c in (32,64,128)})
    with ZipFile(trial.OUT/'packing-evidence.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((trial.WORK/'test/labels').glob('*/*')):
            if p.name in ('packed.json','pack.log'): z.write(p,p.relative_to(trial.WORK))
    trial.save('outcome.json',dict(**result,packed_labels=packed,metrics=metrics,freeze_sha256=sha256(raw).hexdigest()))
    print(json.dumps(metrics,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('stage',choices=['prepare','freeze','measure']); args=p.parse_args()
    {'prepare':prepare,'freeze':freeze,'measure':measure}[args.stage]()
