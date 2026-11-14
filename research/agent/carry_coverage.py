"""Bounded comparison coverage with frozen carry predictions before fresh labels."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from calibration_gate import ROOT, predict, run_synthesis, verify_rtl_batch, read
from resource_evidence import inventory, blob

OUT=Path(__file__).resolve().parent/'carry-coverage'
WORK=ROOT/'generated/carry-coverage'
PATTERNS=['sltiu(addi(in0,{}),2)','or(sltiu(addi(in0,{}),2),sltiu(in1,1))',
          'slti(addi(in0,{}),0)','add(sltiu(addi(in0,{}),2),in1)']

def save(name,value):
    OUT.mkdir(exist_ok=True)
    with (OUT/name).open('x') as f: json.dump(value,f,indent=2,allow_nan=False); f.write('\n')

def prepare():
    history=set(read('results/control-sharing-coverage-data/historical-formulas.json'))
    for p in OUT.parent.glob('*/freeze.json'): history.update(json.loads(p.read_text()).get('formulas',[]))
    history.update(r['formula'] for r in read('results/feature-comparison/rows.json'))
    groups=[]
    for pattern in PATTERNS:
        choices=[pattern.format(k) for k in range(101,1024,8) if pattern.format(k) not in history][:8]
        assert len(choices)==8
        groups.append(choices)
    save('plan.json',dict(train=[f for g in groups for f in g[:4]],test=[f for g in groups for f in g[4:]],
                         scope='Four related comparison templates; parameter transfer only',fits=2,workers=1,
                         caps=[32,64,128],history_size=len(history)))

def measure(stage,forms):
    work=WORK/stage
    proof=verify_rtl_batch(forms,work/'proof',random_vectors=256,seed=20261125,timeout=30)
    assert proof['verified']
    labels=[]
    for i,formula in enumerate(forms):
        folder=work/'labels'/str(i)
        m=run_synthesis(formula,folder,timeout=15)
        cells=json.loads((folder/'ice40-netlist.json').read_text())['modules']['candidate']['cells']
        counts=Counter(c['type'] for c in cells.values())
        assert counts['SB_CARRY']==m['ice40_carry_count'] and counts['SB_LUT4']==m['ice40_lut4_count']
        labels.append(dict(carry=counts['SB_CARRY'],lut4=counts['SB_LUT4']))
    with ZipFile(OUT/(stage+'-evidence.zip'),'x',ZIP_DEFLATED) as archive:
        for p in sorted((work/'labels').glob('*/*'))+sorted((work/'proof').iterdir()):
            if p.is_file(): archive.write(p,p.relative_to(work))
    return dict(labels=labels,rtl_checks=proof['total_comparisons'])

def freeze(*, comparison_route=False):
    plan=json.loads((OUT/'plan.json').read_text())
    train=json.loads((OUT/'train.json').read_text())
    _,verified=inventory(); xs=[]; ys=[]; seen=set()
    sources=json.loads(blob('research/agent/carry-baseline.json'))['sources']
    for source in sources:
        path=source['path']; rows=json.loads(blob(path+'/candidates.json'))
        x=predict.matrix(rows,json.loads(blob(path+'/features.json')))
        for row,v in zip(rows,x):
            f=row['formula']
            if f in seen: continue
            seen.add(f); xs.append(v); ys.append(verified[f]['carry'])
    assert len(xs)==256 and not seen.intersection(plan['train']+plan['test'])
    model=predict.load('base')
    rows=[dict(formula=f) for f in plan['train']+plan['test']]
    x,_=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=model.frozen_tool).matrix(rows,workers=1)
    idx=predict.runtime.mapping_indices(); tx=x[:16,idx]; qx=x[16:,idx]; orig=np.asarray(xs)[:,idx]
    predictions={}
    for name,a,b in [('control',orig,ys),('coverage',np.vstack([orig,tx]),ys+[r['carry'] for r in train['labels']])]:
        forest=ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(a,b)
        predictions[name]=forest.predict(qx).tolist()
    if comparison_route:
        from carry_router import route
        predictions['routed']=route(plan['test'],predictions['control'],predictions['coverage'])
    lut=[r['predicted_lut4'] for r in model.predict_features(rows[16:],x[16:])]
    save('freeze.json',dict(formulas=plan['test'],predictions=predictions,lut_predictions=lut,
                           plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),
                           train_sha256=sha256((OUT/'train.json').read_bytes()).hexdigest()))

def evaluate():
    raw=(OUT/'freeze.json').read_bytes(); f=json.loads(raw)
    result=measure('test',f['formulas']); y=np.array([r['carry'] for r in result['labels']])
    lower=np.array([max(r.values()) for r in result['labels']]); scores={}
    for name,values in f['predictions'].items():
        p=np.array(values); bound=np.maximum(p,f['lut_predictions'])
        scores[name]=dict(carry_mae=float(abs(p-y).mean()),template_mae=abs(p-y).reshape(4,4).mean(axis=1).tolist(),
                         worst_under=float(max(0,max(y-p))),
                         lower_bound_caps={cap:dict(false_accept=int(sum((bound<=cap)&(lower>cap))),false_reject=int(sum((bound>cap)&(lower<=cap)))) for cap in (32,64,128)})
    save('outcome.json',dict(**result,metrics=scores,freeze_sha256=sha256(raw).hexdigest()))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('stage',choices=['prepare','train','freeze','test']); stage=p.parse_args().stage
    if stage=='prepare': prepare()
    elif stage=='train': save('train.json',measure('train',json.loads((OUT/'plan.json').read_text())['train']))
    elif stage=='freeze': freeze()
    else: evaluate()
