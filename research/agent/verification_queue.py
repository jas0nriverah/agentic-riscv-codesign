"""Replay a label-blind, fixed-size synthesis verification queue on historical panels."""
import argparse
import json
import math
import numpy as np
from tree_disagreement import predict, read, REVISION

CAPS = np.array([32,64,128])


def queues(model, panel, directional=False):
    rows = read(f'results/{panel}/candidates.json')
    x = predict.matrix(rows, read(f'results/{panel}/features.json'))
    points = model.predict_features(rows, x)
    base = np.array([r['predicted_lut4'] for r in points])
    trees = np.array([t.predict(x[:,predict.runtime.mapping_indices()]) for t in model.estimator.estimators_])
    trees[:,predict.runtime.v5.original_zero(x[:,:len(predict.runtime.v5.columns())])] = 0
    votes = ((trees[:,:,None]<=CAPS) != (base[:,None]<=CAPS)).mean(axis=0)
    priorities = {'tree_votes':votes.sum(axis=1),
                  'cap_distance':-np.min(np.abs(base[:,None]-CAPS),axis=1)}
    if directional:
        accepts = base[:, None] <= CAPS
        priorities['accept_votes'] = (votes * accepts).sum(axis=1)
        priorities['accept_distance'] = -np.min(np.where(accepts, CAPS-base[:, None], np.inf),axis=1)
    count = math.floor(len(rows)*.1)
    # One measurement resolves all three cap decisions. Ties retain input order.
    return rows, base, {k:np.argsort(-v,kind='stable')[:count] for k,v in priorities.items()}


def evaluate(model,panel,directional=False):
    rows, base, selected = queues(model,panel,directional)
    obs = read(f'results/{panel}/observations.json')['rows']
    assert [r['formula'] for r in obs] == [r['formula'] for r in rows]
    assert np.array_equal(base,[r['predictions']['base'] for r in obs])
    truth = np.array([r['measured_lut4'] for r in obs])
    fa = (base[:,None]<=CAPS) & (truth[:,None]>CAPS)
    fr = (base[:,None]>CAPS) & (truth[:,None]<=CAPS)
    counts = {}
    for name, ids in selected.items():
        counts[name] = dict(indices=ids.tolist(), caught_fa=fa[ids].sum(axis=0).tolist(),
                            caught_fr=fr[ids].sum(axis=0).tolist())
        if directional:
            counts[name]['caught_fa_rows'] = [
                dict(index=int(i), formula=rows[i]['formula'], prediction=float(base[i]),
                     measured=float(truth[i]), caps=CAPS[fa[i]].tolist()) for i in ids if fa[i].any()]
    n = len(selected['tree_votes'])
    return dict(rows=len(rows), verification_budget=n, base_fa=fa.sum(axis=0).tolist(),
                base_fr=fr.sum(axis=0).tolist(), strategies=counts,
                uniform_expected_errors_caught=float((fa.sum()+fr.sum())*n/len(rows)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directional',action='store_true')
    args=parser.parse_args()
    model=predict.load('base')
    print(json.dumps(dict(revision=REVISION,caps=CAPS.tolist(),
                          panels={p:evaluate(model,p,args.directional) for p in ('research-baselines','application-transfer','arithmetic-stress')}),
                     indent=2))
