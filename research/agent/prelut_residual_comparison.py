"""Fixed residual correction over saved positive linear development models."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import time
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from prelut_compact_comparison import metrics

HERE=Path(__file__).resolve().parent
OUT=HERE/'prelut-residual-comparison'
SOURCES=['prelut-development-corpus/outcome.json','prelut-positive-comparison/outcome.json','prelut_compact_comparison.py']


def linear(x,model):
    return np.maximum(0,(x-model['mean'])/model['scale']@np.asarray(model['coefficients'])+model['intercept'])


def prepare():
    OUT.mkdir(exist_ok=True)
    plan=dict(source_sha256={s:sha256((HERE/s).read_bytes()).hexdigest() for s in SOURCES},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
              parameters=dict(n_estimators=64,min_samples_leaf=2,max_features=1.0,random_state=2026111402,n_jobs=1),
              fits=8,workers=1,new_labels=0,rule='Reuse fixed positive linear fold models. Fit forest to training residuals only; add correction and clip at zero. Route outside training min/max to unchanged count forest. No tuning or rounding.',
              scope='Consumed development comparison; no independent accuracy claim. Both count forest and supported-positive model are references.')
    with (OUT/'plan.json').open('x') as f:json.dump(plan,f,indent=2)


def run():
    plan=json.loads((OUT/'plan.json').read_text())
    for s,h in plan['source_sha256'].items():
        if sha256((HERE/s).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Implementation changed')
    rows=json.loads((HERE/SOURCES[0]).read_text())['rows'];prior=json.loads((HERE/SOURCES[1]).read_text())['results']
    x=np.asarray([r['compact'][:8] for r in rows]);y=np.asarray([r['label'] for r in rows]);results={};started=time.monotonic()
    for axis,r in prior.items():
        p=np.full(64,np.nan);models=[]
        for g,m in enumerate(r['models']):
            train=m['train'];test=m['test']
            if set(train)&set(test):raise ValueError('Fold overlap')
            base=linear(x[test],m)
            if not np.allclose(base,np.asarray(r['arms']['positive']['predictions'])[test],rtol=0,atol=1e-12):raise ValueError('Linear replay failed')
            residual=y[train]-linear(x[train],m)
            model=ExtraTreesRegressor(**plan['parameters']).fit(x[train],residual)
            p[test]=np.maximum(0,base+model.predict(x[test]))
            path=OUT/f'{axis}-{g}.joblib';joblib.dump(model,path,compress=3)
            replay=joblib.load(path).predict(x[test])
            if not np.array_equal(replay,model.predict(x[test])):raise ValueError('Saved forest replay failed')
            models.append(dict(path=path.name,sha256=sha256(path.read_bytes()).hexdigest(),train=train,test=test,base_model=m))
        outside=np.asarray(r['outside_training_range']);forest=np.asarray(r['arms']['forest']['predictions'])
        arms=dict(forest=forest,supported_positive=np.asarray(r['arms']['supported_positive']['predictions']),residual=p,supported_residual=np.where(outside,forest,p))
        results[axis]=dict(models=models,arms={a:dict(predictions=v.tolist(),metrics=metrics(v,y,rows)) for a,v in arms.items()})
    record=dict(results=results,seconds=time.monotonic()-started,fit_count=8,plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest())
    with (OUT/'outcome.json').open('x') as f:json.dump(record,f,indent=2)
    for axis,r in results.items():
        for a,v in r['arms'].items():print(axis,a,v['metrics'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();{'prepare':prepare,'run':run}[a.stage]()
