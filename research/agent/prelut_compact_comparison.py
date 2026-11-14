"""Fixed three-arm ablation over a broader consumed corpus."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import time
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from prelut_grouped_comparison import PARAMETERS

HERE=Path(__file__).resolve().parent
OUT=HERE/'prelut-compact-comparison'
SOURCE=HERE/'prelut-development-corpus/outcome.json'

def fold_ids(rows,axis):
    if axis=='structure':return [r['structure'] for r in rows]
    if axis=='constant':return [int(sha256(str(r['constant']).encode()).hexdigest()[:8],16)%4 for r in rows]
    raise ValueError('Unknown axis')

def metrics(p,y,rows):
    e=np.abs(p-y)
    m=dict(mae=float(e.mean()),worst_under=float(max(0,max(y-p))),worst_over=float(max(0,max(p-y))))
    for g in range(4):m[f'group_{g}_mae']=float(e[[r['structure']==g for r in rows]].mean())
    for c in [32,64,128]:
        m[f'cap{c}_false_accept']=int(sum((p<=c)&(y>c)))
        m[f'cap{c}_false_reject']=int(sum((p>c)&(y<=c)))
    return m

def prepare():
    OUT.mkdir(exist_ok=True)
    plan=dict(source_sha256=sha256(SOURCE.read_bytes()).hexdigest(),implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
              parameters=PARAMETERS,arms=['counts','compact','full_graph'],axes=['constant','structure'],fits=24,workers=1,new_labels=0,
              scope='Consumed development, no tuning. Constants grouped by fixed SHA256 modulo4; structures held out whole. No independent gain or promotion.')
    with (OUT/'plan.json').open('x') as f:json.dump(plan,f,indent=2)

def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(SOURCE.read_bytes()).hexdigest()!=plan['source_sha256'] or sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Frozen inputs changed')
    rows=json.loads(SOURCE.read_text())['rows'];y=np.asarray([r['label'] for r in rows]);compact=np.asarray([r['compact'] for r in rows])
    arrays=dict(counts=compact[:,:8],compact=compact,full_graph=np.column_stack([compact[:,:8],[r['graph'] for r in rows]]))
    results={};started=time.monotonic()
    for axis in plan['axes']:
        groups=np.asarray(fold_ids(rows,axis));results[axis]={}
        for arm,x in arrays.items():
            pred=np.full(len(y),np.nan);folds=[]
            for group in range(4):
                train=np.flatnonzero(groups!=group);test=np.flatnonzero(groups==group)
                if not len(test) or not len(train):raise ValueError('Empty fold')
                model=ExtraTreesRegressor(**plan['parameters']).fit(x[train],y[train]);pred[test]=model.predict(x[test])
                folds.append(dict(train=train.tolist(),test=test.tolist()))
            results[axis][arm]=dict(predictions=pred.tolist(),metrics=metrics(pred,y,rows),folds=folds)
    report=dict(seconds=time.monotonic()-started,results=results,plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),fit_count=24)
    with (OUT/'outcome.json').open('x') as f:json.dump(report,f,indent=2)
    for axis,arms in results.items():
        for arm,r in arms.items():print(axis,arm,r['metrics'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();{'prepare':prepare,'run':run}[a.stage]()
