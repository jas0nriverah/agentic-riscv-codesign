"""Test a fixed median rule in the top quarter of each panel by tree disagreement."""
import json
import sys

import numpy as np
from scipy.stats import spearmanr

from retrieve import ROOT, REVISION
from check_width_transfer import read

sys.path.insert(0, str(ROOT/'scripts'))
import predict
from reproduce import summarize


def run_panel(model, name):
    prefix = f'results/{name}'
    rows = read(prefix+'/candidates.json')
    data = read(prefix+'/observations.json')
    x = predict.matrix(rows, read(prefix+'/features.json'))
    points = model.predict_features(rows, x)
    base = np.array([r['predicted_lut4'] for r in points])
    spread = np.array([r['tree_disagreement_lut4'] for r in points])
    observations = data['rows']
    assert [r['formula'] for r in observations] == [r['formula'] for r in points]
    assert np.array_equal(base, [r['predictions']['base'] for r in observations])
    truth = np.array([r['measured_lut4'] for r in observations])
    selected = x[:,predict.runtime.mapping_indices()]
    median = np.median([t.predict(selected) for t in model.estimator.estimators_],axis=0)
    threshold = float(np.quantile(spread, .75))
    active = (spread >= threshold) & (spread > 0)
    candidate = np.where(active,median,base)
    for cap in (32,64,128):
        candidate = np.where(base<=cap,np.minimum(candidate,cap),np.maximum(candidate,np.nextafter(float(cap),np.inf)))
        assert np.array_equal(base<=cap,candidate<=cap)
    for row, estimate in zip(observations,candidate):
        row['predictions']['disagreement_median'] = float(estimate)
    data['primary_models'] = ['base','disagreement_median']
    summary = summarize(data)['models']
    err = abs(base-truth)
    return dict(count=len(rows), active=int(active.sum()),changed=int((candidate!=base).sum()),
                spread_threshold=threshold,rank_correlation=float(spearmanr(spread,err).statistic),
                active_base_mae=float(err[active].mean()),other_base_mae=float(err[~active].mean()),
                active_candidate_mae=float(abs(candidate[active]-truth[active]).mean()),
                models={k:v for k,v in summary.items() if k in data['primary_models']})


if __name__ == '__main__':
    model = predict.load('base')
    panels = {name:run_panel(model,name) for name in ('research-baselines','application-transfer','arithmetic-stress')}
    print(json.dumps(dict(revision=REVISION, panels=panels),indent=2,allow_nan=False))
