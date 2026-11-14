"""Fixed-budget development ablation; consumed data, no fresh validation claim."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import time
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from review_packed import scores

HERE=Path(__file__).resolve().parent
OUT=HERE/'prelut-grouped-comparison'
SOURCES=['prelut-graph-probe/outcome.json','reverse-mapping-probe/outcome.json','reverse-regime-validation/outcome.json','reverse-regime-validation/plan.json']
PARAMETERS=dict(n_estimators=64, max_features=1.0, min_samples_leaf=1, random_state=2026111402, n_jobs=1)


def folds(axis):
    if axis not in ('constant','structure'):raise ValueError('Unknown grouping')
    groups=np.asarray([i%4 if axis=='constant' else i//4 for i in range(16)])
    return [(np.flatnonzero(groups!=g),np.flatnonzero(groups==g)) for g in range(4)]


def prepare():
    OUT.mkdir(exist_ok=True)
    plan=dict(scope='Consumed16-circuit development ablation, features designed after inspecting these labels. Grouped held-out predictions do not erase that selection bias.',
              sources={s:sha256((HERE/s).read_bytes()).hexdigest() for s in SOURCES},
              implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),parameters=PARAMETERS,
              arms=['cell_counts','counts_plus_graph'],axes=['constant','structure'],fits=16,workers=1,new_labels=0,
              rule='No tuning or feature selection. Fit on12, predict4 per fold. Retain all metrics, not only mean error. No promotion from this development experiment.')
    with (OUT/'plan.json').open('x') as f:json.dump(plan,f,indent=2)


def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if plan['implementation_sha256']!=sha256(Path(__file__).read_bytes()).hexdigest():raise ValueError('Implementation changed')
    for s,h in plan['sources'].items():
        if sha256((HERE/s).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    graph=json.loads((HERE/SOURCES[0]).read_text())['features']
    rows=json.loads((HERE/SOURCES[1]).read_text())['rows']
    labels=json.loads((HERE/SOURCES[2]).read_text())['packed_labels']
    columns=['$_NOT_','$_XOR_','$__ICE40_CARRY_WRAPPER','$lut']
    if any(set(r['stages']['gates']['cell_types'])-set(columns) for r in rows):raise ValueError('Unexpected cell vocabulary')
    counts=np.array([[r['stages']['gates']['cell_types'].get(c,0) for c in columns] for r in rows])
    matrices={'cell_counts':counts,'counts_plus_graph':np.column_stack([counts,graph])}
    result={};started=time.monotonic()
    for axis in plan['axes']:
        result[axis]={}
        for arm,x in matrices.items():
            p=np.full(16,np.nan);assignments=[]
            for train,test in folds(axis):
                if set(train)&set(test):raise ValueError('Fold overlap')
                model=ExtraTreesRegressor(**PARAMETERS).fit(x[train],np.asarray(labels)[train])
                p[test]=model.predict(x[test]);assignments.append(dict(train=train.tolist(),test=test.tolist()))
            result[axis][arm]=dict(predictions=p.tolist(),metrics=scores(p.tolist(),labels),folds=assignments)
    record=dict(scope=plan['scope'],seconds=time.monotonic()-started,fit_count=16,parameters=PARAMETERS,
                plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),results=result)
    with (OUT/'outcome.json').open('x') as f:json.dump(record,f,indent=2)
    print(json.dumps(record,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args()
    {'prepare':prepare,'run':run}[a.stage]()
