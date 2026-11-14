"""Prospective within-template residual transfer with fixed cap-preserving routing."""
import argparse
import hashlib
import json
from pathlib import Path
from time import monotonic
from zipfile import ZipFile, ZIP_DEFLATED
from collections import Counter
import numpy as np
from prospective_queue import TEMPLATES, CAPS, ROOT, predict, verify_rtl_batch, run_synthesis
from retrieve import git

HERE = Path(__file__).resolve().parent
DEST = HERE/'template-pilot'
WORK = ROOT/'generated/template-pilot'
PARENT = '09be41f6'
PARAMS = [(11,31),(89,127),(211,511),(419,1021),(773,4093),(997,16381),(1231,49151),(1901,1048573)]


def save(name, value):
    DEST.mkdir(exist_ok=True)
    with (DEST/name).open('x') as f:
        json.dump(value,f,indent=2,allow_nan=False)
        f.write('\n')


def freeze():
    old = [json.loads(git('show',f'{PARENT}:research/agent/queue-pilot/{k}.json')) for k in ('freeze','outcome')]
    assert len(old[0]['formulas'])==len(old[1]['labels'])==12
    residual = np.array([r['lut4'] for r in old[1]['labels']])-np.array(old[0]['predictions'])
    shifts = np.median(residual.reshape(3,4),axis=1)
    history=set(old[0]['formulas'])
    history.update(json.loads((ROOT/'results/control-sharing-coverage-data/historical-formulas.json').read_text()))
    for path in ('control-sharing-coverage-data/candidates','control-sharing-coverage-validation/pool-candidates'):
        history.update(r['formula'] for r in json.loads((ROOT/f'results/{path}.json').read_text()))
    rows=[dict(formula=t.format(k=k,m=m)) for t in TEMPLATES for k,m in PARAMS]
    formulas=[r['formula'] for r in rows]
    assert len(set(formulas))==24 and not history.intersection(formulas)
    model=predict.load('base')
    x,_=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=model.frozen_tool).matrix(rows,workers=1)
    base=np.array([p['predicted_lut4'] for p in model.predict_features(rows,x)])
    adjusted=np.maximum(0,base+np.repeat(shifts,len(PARAMS)))
    for cap in CAPS:
        adjusted=np.where(base<=cap,np.minimum(adjusted,cap),np.maximum(adjusted,np.nextafter(float(cap),np.inf)))
        assert np.array_equal(adjusted<=cap,base<=cap)
    distance=np.min(abs(base[:,None]-CAPS),axis=1).reshape(3,8)
    selected=np.concatenate([8*i+np.argsort(d,kind='stable')[:4] for i,d in enumerate(distance)])
    save('freeze.json',dict(parent=PARENT,tool=model.frozen_tool,history_size=len(history),
         formulas=formulas,base=base.tolist(),adjusted=adjusted.tolist(),offsets=shifts.tolist(),selected=selected.tolist()))


def measure():
    raw=(DEST/'freeze.json').read_bytes()
    f=json.loads(raw)
    ids=f['selected']
    formulas=[f['formulas'][i] for i in ids]
    start=monotonic()
    proof=verify_rtl_batch(formulas,WORK/'proof',random_vectors=256,seed=20261114,timeout=25)
    assert proof['verified']
    labels=[]
    for i in ids:
        out=WORK/'labels'/str(i)
        result=run_synthesis(f['formulas'][i],out,timeout=10)
        cells=json.loads((out/'ice40-netlist.json').read_text())['modules']['candidate']['cells']
        counted=Counter(c['type'] for c in cells.values())['SB_LUT4']
        assert result['ice40_lut4_count']==counted
        labels.append(counted)
    y=np.array(labels)
    metrics={}
    for key in ('base','adjusted'):
        p=np.array(f[key])[ids]
        e=abs(y-p)
        metrics[key]=dict(mae=float(e.mean()),positive_mape=float(100*(e[y>0]/y[y>0]).mean()),
                          template_mae=e.reshape(3,4).mean(axis=1).tolist(),
                          worst_under=float(max(0,np.max(y-p))),
                          fa=((p[:,None]<=CAPS)&(y[:,None]>CAPS)).sum(axis=0).tolist(),
                          fr=((p[:,None]>CAPS)&(y[:,None]<=CAPS)).sum(axis=0).tolist())
    with ZipFile(DEST/'evidence.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((WORK/'labels').glob('*/*'))+sorted((WORK/'proof').iterdir()):
            if p.is_file(): z.write(p,p.relative_to(WORK))
    save('outcome.json',dict(freeze_sha256=hashlib.sha256(raw).hexdigest(),selected=ids,labels=labels,
         rtl_checks=proof['total_comparisons'],measurement_seconds=monotonic()-start,metrics=metrics,
         evidence_sha256=hashlib.sha256((DEST/'evidence.zip').read_bytes()).hexdigest()))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    freeze() if parser.parse_args().stage=='freeze' else measure()
