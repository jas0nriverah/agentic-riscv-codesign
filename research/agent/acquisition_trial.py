"""Offline acquisition trial using archived group-disjoint partitions and labels."""
from io import BytesIO
import argparse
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


def diverse_batch(x, seed, pool, spread):
    # Choose 16 spread-out feature vectors from the top 64 uncertain cases.
    candidates = np.argsort(-spread, kind='stable')[:64]
    features = np.log1p(x[pool[candidates]])
    scale = np.std(np.log1p(x[seed]), axis=0)
    features /= np.where(scale > 0, scale, 1)
    chosen = [0]
    nearest = np.full(len(candidates), np.inf)
    while len(chosen) < 16:
        delta = features - features[chosen[-1]]
        nearest = np.minimum(nearest, np.einsum('ij,ij->i', delta, delta))
        nearest[chosen] = -np.inf
        chosen.append(int(np.argmax(nearest)))
    return pool[candidates[chosen]]


def run(diversity=False):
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
    names = ('diverse',) if diversity else ('seed','random','disagreement')
    predictions = {arm:np.full(len(y),np.nan) for arm in names}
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
        if diversity:
            choices = dict(diverse=diverse_batch(x, seed, pool, spread))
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
                fits=10 if diversity else 15,labels_per_acquisition=16,elapsed_seconds=monotonic()-start)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--diversity', action='store_true')
    print(json.dumps(run(parser.parse_args().diversity),indent=2))
