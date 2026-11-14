"""Development comparison using measured neighbors from other training folds."""
import json
from io import BytesIO

import numpy as np
from scipy.spatial.distance import cdist

from retrieve import git, REVISION, ROOT
import subprocess


def compare():
    folder = 'results/feature-comparison'
    points = json.loads(git('show', f'{REVISION}:{folder}/predictions.json'))
    data = subprocess.check_output(['git', 'show', f'{REVISION}:{folder}/inputs.npz'], cwd=ROOT)
    with np.load(BytesIO(data)) as saved:
        x = np.log1p(saved['x'])
        truth = saved['y']
    base = np.array([r['predicted_lut4']['mapping217'] for r in points])
    folds = np.array([r['validation_fold'] for r in points])
    groups = np.array([r['group'] for r in points])
    assert np.array_equal(truth, [r['actual_lut4'] for r in points])
    pred = base.copy()
    for fold in np.unique(folds):
        train, test = folds != fold, folds == fold
        assert not set(groups[train]) & set(groups[test])
        scale = x[train].std(axis=0)
        scale[scale == 0] = 1
        distance = cdist(x[test]/scale, x[train]/scale)
        nearest = np.argsort(distance, kind='stable')[:, :5]
        proposed = .8*base[test] + .2*np.median(truth[train][nearest], axis=1)
        # Retain the incumbent's cap decisions at every observed budget.
        for cap in (32, 64, 128):
            proposed = np.where(base[test] <= cap, np.minimum(proposed, cap),
                                np.maximum(proposed, np.nextafter(float(cap), np.inf)))
        pred[test] = proposed
    def metrics(p):
        err = abs(p-truth)
        return dict(group_macro_mae=float(np.mean([err[groups==g].mean() for g in np.unique(groups)])),
                    mae=float(err.mean()), positive_mape=float(100*np.mean(err[truth>0]/truth[truth>0])),
                    worst_underestimate=float(np.max(truth-p)),
                    caps={str(c): dict(false_accept=int(np.sum((p<=c)&(truth>c))),
                                       false_reject=int(np.sum((p>c)&(truth<=c)))) for c in (32,64,128)})
    assert all(np.array_equal(base<=c, pred<=c) for c in (32,64,128))
    return dict(revision=REVISION, scope='Consumed grouped development folds', cases=len(points),
                groups=len(np.unique(groups)), columns=x.shape[1], baseline=metrics(base), retrieval=metrics(pred))


if __name__ == '__main__':
    print(json.dumps(compare(), indent=2))
