"""Fixed packed-area coverage experiment with prediction-before-label validation."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
import packed_validation as native
from packed_features import ROOT,predict,blob,HERE

OUT=HERE/'arithmetic-packed'; WORK=ROOT/'generated/arithmetic-packed'
native.trial.OUT=OUT; native.trial.WORK=WORK

def save(name,value): native.trial.save(name,value)
def read(name): return json.loads((OUT/name).read_text())
def prepare():
    history=set()
    def collect(value):
        if isinstance(value,str) and '(' in value:
            try: history.add(predict.parse_formula(value).canonical())
            except ValueError: pass
        elif isinstance(value,list):
            for v in value: collect(v)
        elif isinstance(value,dict):
            for v in value.values(): collect(v)
    paths=sorted((ROOT/'results').rglob('*.json'))+sorted(HERE.rglob('*.json'))
    for p in paths:
        try: collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError): pass
    patterns=['sub(slli(add(in0,in1),{s}),addi(in1,{k}))','add(slli(sub(in0,in1),{s}),addi(in1,{k}))',
              'sub(slli(add(in0,in1),{s}),in1)','sub(in0,srai(in1,{s}))']
    groups=[]
    for pattern in patterns:
        candidates=[]
        for s in range(1,32):
            f=pattern.format(s=s,k=733+18*s)
            if f not in history and f not in candidates: candidates.append(f)
        assert len(candidates)>=8
        groups.append(candidates[:8])
    train=[f for g in groups for f in g[::2]]; test=[f for g in groups for f in g[1::2]]
    assert len(set(train+test))==32 and not set(train+test)&history
    save('plan.json',dict(train=train,test=test,fits=2,workers=1,measurements=32,history_size=len(history),history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),scope='Exact-new related arithmetic templates; alternating shift values, not independent application transfer',gate='Reject if any fresh subgroup MAE or cap32/64/128 false-accept/reject count worsens; inspect consumed-panel regressions separately'))

def train():
    forms=read('plan.json')['train']; result=native.trial.measure('train',forms)
    binary=Path(shutil.which('nextpnr-ice40')).resolve()
    assert sha256(binary.read_bytes()).hexdigest()==json.loads((HERE/'qoi-packing/outcome.json').read_text())['binary_sha256']
    packed=[]
    for i in range(16):
        folder=WORK/'train/labels'/str(i)
        cmd=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'ice40-netlist.json'),'--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=15); log=r.stdout+r.stderr
        assert r.returncode==0; (folder/'pack.log').write_text(log)
        cells=json.loads((folder/'packed.json').read_text())['modules']['top']['cells']
        count=Counter(c['type'] for c in cells.values())['ICESTORM_LC']
        assert count==int(re.search(r'ICESTORM_LC:\s+(\d+)/',log).group(1)); packed.append(count)
    with ZipFile(OUT/'train-packing.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((WORK/'train/labels').glob('*/*')):
            if p.name in ('packed.json','pack.log'):z.write(p,p.relative_to(WORK))
    save('train.json',dict(**result,packed_labels=packed))

def freeze():
    plan=read('plan.json'); original=json.loads((ROOT/'results/feature-comparison/rows.json').read_text())
    full=json.loads((HERE/'full-packed/outcome.json').read_text()); cols=json.loads((ROOT/'results/feature-comparison/columns.json').read_text())
    idx=predict.runtime.mapping_indices()
    with np.load(ROOT/'results/feature-comparison/inputs.npz') as data:x=data['x'][:,[cols.index(c) for c in predict.runtime.mapping_columns()]]
    extra={}
    for source in json.loads(blob('research/agent/carry-baseline.json'))['sources']:
        path=source['path']; rows=json.loads(blob(path+'/candidates.json')); mx=predict.matrix(rows,json.loads(blob(path+'/features.json')))
        extra.update({r['formula']:v[idx] for r,v in zip(rows,mx)})
    base=predict.load('base'); extractor=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=base.frozen_tool)
    compare=json.loads((HERE/'carry-coverage/plan.json').read_text())['train']
    cx,_=extractor.matrix([dict(formula=f) for f in compare],workers=1);extra.update({f:v[idx] for f,v in zip(compare,cx)})
    targets=json.loads((HERE/'packed-baseline/outcome.json').read_text())['training']
    x=np.vstack([x,[extra[r['formula']] for r in targets]]); y=full['training_labels']+[r['packed_logic_cells'] for r in targets]
    fitforms={r['formula'] for r in original+targets}; assert len(fitforms)==len(y)==1937
    assert not fitforms&set(plan['train']+plan['test']) and not set(plan['train'])&set(plan['test'])
    tx,_=extractor.matrix([dict(formula=f) for f in plan['train']],workers=1)
    models={a:ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(mx,my) for a,mx,my in [('control',x,y),('coverage',np.vstack([x,tx[:,idx]]),y+read('train.json')['packed_labels'])]}
    def predictions(forms):
        qx,_=extractor.matrix([dict(formula=f) for f in forms],workers=1)
        return {a:m.predict(qx[:,idx]).tolist() for a,m in models.items()}
    consumed={}
    for name,panel in json.loads((HERE/'packed-features.json').read_text())['panels'].items():
        p=predictions(panel['formulas']); assert np.array_equal(p['control'],panel['predictions']['selected'])
        consumed[name]=dict(formulas=panel['formulas'],labels=panel['labels'],predictions=p)
    save('consumed-replay.json',consumed)
    save('packed-freeze.json',dict(formulas=plan['test'],predictions=predictions(plan['test']),training_rows=dict(control=1937,coverage=1953),parameters=predict.runtime.FIXED_PARAMETERS,source_sha256={p:sha256((OUT/p).read_bytes()).hexdigest() for p in ('plan.json','train.json')}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','train','freeze','test']);s=p.parse_args().stage
    {'prepare':prepare,'train':train,'freeze':freeze,'test':native.measure}[s]()
