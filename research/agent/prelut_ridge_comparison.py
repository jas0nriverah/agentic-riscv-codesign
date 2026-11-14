"""Fixed regularized linear comparison on consumed pre-LUT cell counts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import time
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from prelut_compact_comparison import fold_ids, metrics

HERE=Path(__file__).resolve().parent
OUT=HERE/'prelut-ridge-comparison'
SOURCES=['prelut-development-corpus/outcome.json','prelut-compact-comparison/outcome.json','prelut_compact_comparison.py']

def prepare():
    OUT.mkdir(exist_ok=True)
    plan=dict(sources={s:sha256((HERE/s).read_bytes()).hexdigest() for s in SOURCES},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
              parameters=dict(alpha=1.0,fit_intercept=True,solver='svd'),scaling='StandardScaler fit inside each training fold',features='first8 cell-count descriptors',
              prediction='clip at zero, no rounding; rounded predictions reported only as a prespecified secondary arm',
              fits=8,workers=1,new_labels=0,scope='Consumed development comparison, not independent validation; no tuning. Unchanged stored count-forest predictions are reference.')
    with (OUT/'plan.json').open('x') as f:json.dump(plan,f,indent=2)

def run():
    plan=json.loads((OUT/'plan.json').read_text())
    for name,digest in plan['sources'].items():
        if sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Source changed')
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Implementation changed')
    rows=json.loads((HERE/SOURCES[0]).read_text())['rows'];reference=json.loads((HERE/SOURCES[1]).read_text())['results']
    x=np.asarray([r['compact'][:8] for r in rows]);y=np.asarray([r['label'] for r in rows]);results={};started=time.monotonic()
    for axis in ['constant','structure']:
        groups=np.asarray(fold_ids(rows,axis));p=np.full(len(y),np.nan);models=[]
        for g in range(4):
            train=np.flatnonzero(groups!=g);test=np.flatnonzero(groups==g)
            frozen=reference[axis]['counts']['folds'][g]
            if train.tolist()!=frozen['train'] or test.tolist()!=frozen['test']:raise ValueError('Fold changed')
            pipeline=make_pipeline(StandardScaler(),Ridge(**plan['parameters']));pipeline.fit(x[train],y[train])
            p[test]=np.maximum(0,pipeline.predict(x[test]))
            scaler,model=pipeline.steps[0][1],pipeline.steps[1][1]
            models.append(dict(train=train.tolist(),test=test.tolist(),mean=scaler.mean_.tolist(),scale=scaler.scale_.tolist(),coefficients=model.coef_.tolist(),intercept=float(model.intercept_)))
        arms={'forest':np.asarray(reference[axis]['counts']['predictions']),'ridge':p,'ridge_rounded':np.rint(p)}
        results[axis]=dict(models=models,arms={a:dict(predictions=v.tolist(),metrics=metrics(v,y,rows)) for a,v in arms.items()})
    report=dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),seconds=time.monotonic()-started,fit_count=8,results=results)
    with (OUT/'outcome.json').open('x') as f:json.dump(report,f,indent=2)
    for axis,r in results.items():
        for arm,v in r['arms'].items():print(axis,arm,v['metrics'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();{'prepare':prepare,'run':run}[a.stage]()
