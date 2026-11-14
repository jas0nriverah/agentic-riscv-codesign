"""Offline acquisition trial using archived group-disjoint partitions and labels."""
from io import BytesIO
import json
import subprocess
from time import monotonic

import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from tree_disagreement import predict
from check_width_transfer import read
from retrieve import ROOT, REVISION


def metrics(y, p, groups):
    error = abs(y-p)
    return dict(group_mae=float(np.mean([error[groups==g].mean() for g in np.unique(groups)])),
                pooled_mae=float(error.mean()), mape=float(100*np.mean(error[y>0]/y[y>0])),
                worst_under=float(max(0,np.max(y-p))),
                caps={c: [int(np.sum((p<=c)&(y>c))), int(np.sum((p>c)&(y<=c)))] for c in (32,64,128)})


def run():
    start = monotonic()
    folder = 'results/feature-comparison'
    columns = read(f'{folder}/columns.json')
    selected = [columns.index(c) for c in predict.runtime.mapping_columns()]
    records = read(f'{folder}/predictions.json')
    with np.load(BytesIO(subprocess.check_output(
            ['git','show',f'{REVISION}:{folder}/inputs.npz'],cwd=ROOT))) as data:
        x, y = data['x'][:,selected], data['y']
    fold = np.array([r['validation_fold'] for r in records])
    groups = np.array([r['group'] for r in records])
    zero = np.array([r['original_zero_override'] for r in records])
    assert np.array_equal(y,[r['actual_lut4'] for r in records])
    predictions = {arm:np.full(len(y),np.nan) for arm in ('seed','random','disagreement')}
    splits = []
    for test_fold in range(5):
        pool_fold = (test_fold+1)%5
        test, pool = np.flatnonzero(fold==test_fold), np.flatnonzero(fold==pool_fold)
        seed = np.flatnonzero((fold!=test_fold)&(fold!=pool_fold))
        assert all(set(groups[a]).isdisjoint(groups[b]) for a,b in [(test,pool),(test,seed),(pool,seed)])
        def fit(indices):
            return ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(x[indices],y[indices])
        model = fit(seed)
        spread = np.std([tree.predict(x[pool]) for tree in model.estimators_],axis=0)
        spread[zero[pool]] = 0
        choices = dict(random=np.random.default_rng(416+test_fold).choice(pool,16,replace=False),
                       disagreement=pool[np.argsort(-spread,kind='stable')[:16]])
        arms = {}
        for arm in predictions:
            if arm != 'seed':
                model = fit(np.sort(np.r_[seed,choices[arm]]))
            p = model.predict(x[test])
            p[zero[test]] = 0
            predictions[arm][test] = p
            arms[arm] = metrics(y[test],p,groups[test])
        splits.append(dict(test_fold=test_fold,pool_fold=pool_fold,seed_count=len(seed),test_count=len(test),
                           choices={k:v.tolist() for k,v in choices.items()},metrics=arms))
    assert all(np.isfinite(p).all() for p in predictions.values())
    return dict(revision=REVISION,scope='retrospective grouped development replay',folds=splits,
                metrics={k:metrics(y,p,groups) for k,p in predictions.items()},
                fits=15,labels_per_acquisition=16,elapsed_seconds=monotonic()-start)


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
