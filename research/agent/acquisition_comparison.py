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

OUT=HERE/"acquisition-comparison"; WORK=ROOT/"generated/acquisition-comparison"
native.trial.OUT=OUT; native.trial.WORK=WORK
SOURCE=HERE/"active-acquisition"
def save(name,value):native.trial.save(name,value)
def read(name):return json.loads((OUT/name).read_text())

def prepare():
    source=json.loads((SOURCE/'plan.json').read_text())
    active=json.loads((SOURCE/'selection.json').read_text())['selected']
    random=json.loads((SOURCE/'random-control.json').read_text())['selected']
    acquired=sorted({r['formula'] for r in active+random})
    test=[r['formula'] for r in source['reserved_validation']]
    assert len(acquired)==27 and not set(acquired)&set(test)
    save('plan.json',dict(train=source['train'],test=test,acquired=acquired,active=[r['formula'] for r in active],random=[r['formula'] for r in random],fits=4,workers=1,target_measurements=43,gate='Require aggregate and each fresh subgroup MAE and all cap false-accept/reject counts no worse than coverage control; compare active with random separately',source_sha256={n:sha256((SOURCE/n).read_bytes()).hexdigest() for n in ('plan.json','selection.json','random-control.json')}))
    with (OUT/'train.json').open('xb') as f:f.write((SOURCE/'train.json').read_bytes())
def train():
    forms=read('plan.json')['acquired']; result=native.trial.measure('acquisition',forms)
    binary=Path(shutil.which('nextpnr-ice40')).resolve()
    assert sha256(binary.read_bytes()).hexdigest()==json.loads((HERE/'qoi-packing/outcome.json').read_text())['binary_sha256']
    packed=[]
    for i in range(len(forms)):
        folder=WORK/'acquisition/labels'/str(i)
        cmd=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'ice40-netlist.json'),'--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=15); log=r.stdout+r.stderr
        assert r.returncode==0; (folder/'pack.log').write_text(log)
        cells=json.loads((folder/'packed.json').read_text())['modules']['top']['cells']
        count=Counter(c['type'] for c in cells.values())['ICESTORM_LC']
        assert count==int(re.search(r'ICESTORM_LC:\s+(\d+)/',log).group(1)); packed.append(count)
    with ZipFile(OUT/'acquisition-packing.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((WORK/'acquisition/labels').glob('*/*')):
            if p.name in ('packed.json','pack.log'):z.write(p,p.relative_to(WORK))
    save('acquired.json',dict(**result,packed_labels=packed))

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
    base_x=np.vstack([x,tx[:,idx]]); base_y=y+read('train.json')['packed_labels']
    forms=plan['acquired']; ax,_=extractor.matrix([dict(formula=f) for f in forms],workers=1)
    labels=read('acquired.json')['packed_labels']
    assert not fitforms&set(forms) and not set(forms)&set(plan['test']+plan['train'])
    configurations=[('control',x,y),('coverage',base_x,base_y)]
    for arm in ('active','random'):
        ids=[forms.index(f) for f in plan[arm]]
        assert len(ids)==len(set(ids))==16
        configurations.append((arm,np.vstack([base_x,ax[ids][:,idx]]),base_y+[labels[i] for i in ids]))
    models={a:ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(mx,my) for a,mx,my in configurations}
    def predictions(forms):
        qx,_=extractor.matrix([dict(formula=f) for f in forms],workers=1)
        return {a:m.predict(qx[:,idx]).tolist() for a,m in models.items()}
    consumed={}
    for name,panel in json.loads((HERE/'packed-features.json').read_text())['panels'].items():
        p=predictions(panel['formulas']); assert np.array_equal(p['control'],panel['predictions']['selected'])
        consumed[name]=dict(formulas=panel['formulas'],labels=panel['labels'],predictions=p)
    previous=json.loads((HERE/'arithmetic-packed/consumed-replay.json').read_text())
    assert all(consumed[n]['predictions']['coverage']==previous[n]['predictions']['coverage'] for n in consumed)
    save('consumed-replay.json',consumed)
    save('packed-freeze.json',dict(formulas=plan['test'],predictions=predictions(plan['test']),training_rows=dict(control=1937,coverage=1953,active=1969,random=1969),parameters=predict.runtime.FIXED_PARAMETERS,source_sha256={p:sha256((OUT/p).read_bytes()).hexdigest() for p in ('plan.json','train.json','acquired.json')}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','train','freeze','test']);s=p.parse_args().stage
    {'prepare':prepare,'train':train,'freeze':freeze,'test':native.measure}[s]()
