"""Development comparison using measured neighbors from other training folds."""
import re
import argparse
import json
from io import BytesIO

import numpy as np
from scipy.spatial.distance import cdist

from retrieve import git, REVISION, ROOT
import subprocess


def operand_key(formula):
    from isaforge.features import parse_formula
    from isaforge.semantic_features_v7 import _operand_rows

    operands = _operand_rows(parse_formula(formula))
    if len(operands) != 2:
        return ''
    first, second = operands
    operation = first['operation']
    widths = [first['interpreted_width'], second['interpreted_width']]
    if operation != 'mulhsu':
        widths.sort()
    return f'{operation}/{widths[0]}/{widths[1]}'


def compare(size_adjusted=False, match_topology=False, match_width=False, upward_only=False, repair=None):
    folder = 'results/feature-comparison'
    points = json.loads(git('show', f'{REVISION}:{folder}/predictions.json'))
    data = subprocess.check_output(['git', 'show', f'{REVISION}:{folder}/inputs.npz'], cwd=ROOT)
    with np.load(BytesIO(data)) as saved:
        raw = saved['x']
        x = np.log1p(raw)
        truth = saved['y']
    base = np.array([r['predicted_lut4']['mapping217'] for r in points])
    folds = np.array([r['validation_fold'] for r in points])
    groups = np.array([r['group'] for r in points])
    assert np.array_equal(truth, [r['actual_lut4'] for r in points])
    columns = json.loads(git('show', f'{REVISION}:{folder}/columns.json'))
    cover = raw[:, columns.index('original_greedy_lut4_cover')]
    # Keep operand order, operators and input identity. Ignore immediate magnitudes.
    topology = np.array([re.sub(r'(?<![a-zA-Z0-9_])-?\d+', '#', r['formula']) for r in points])
    if match_width:
        width_keys = np.array([operand_key(row['formula']) for row in points])
    active = np.zeros(len(points), dtype=bool)
    pred = base.copy()
    details = []
    for fold in np.unique(folds):
        train, test = folds != fold, folds == fold
        assert not set(groups[train]) & set(groups[test])
        scale = x[train].std(axis=0)
        scale[scale == 0] = 1
        distance = cdist(x[test]/scale, x[train]/scale)
        if match_topology:
            distance = np.where(topology[test, None] == topology[train][None, :], distance, np.inf)
        if match_width:
            keys = width_keys[test, None]
            distance = np.where((keys != '') & (keys == width_keys[train][None, :]), distance, np.inf)
        eligible = np.isfinite(distance).sum(axis=1) >= 5
        active[test] = eligible
        nearest = np.argsort(distance, kind='stable')[:, :5]
        neighbor_ids = np.flatnonzero(train)[nearest]
        estimates = truth[neighbor_ids]
        if size_adjusted:
            # Transport measured area per unit of structural cover to the query.
            estimates = estimates * ((1 + cover[test, None]) / (1 + cover[neighbor_ids]))
        neighbor_estimate = np.median(estimates, axis=1)
        proposed = .8*base[test] + .2*neighbor_estimate
        # Retain the incumbent's cap decisions at every observed budget.
        for cap in (32, 64, 128):
            proposed = np.where(base[test] <= cap, np.minimum(proposed, cap),
                                np.maximum(proposed, np.nextafter(float(cap), np.inf)))
        proposed = np.where(eligible, proposed, base[test])
        if upward_only:
            proposed = np.maximum(proposed, base[test])
        if repair == 'unanimous':
            proposed = np.where(np.all(estimates > base[test, None], axis=1), proposed, base[test])
        elif repair == 'half_step':
            proposed = base[test] + .5*(proposed-base[test])
        pred[test] = proposed
        if size_adjusted:
            for pos, i in enumerate(np.flatnonzero(test)):
                if match_width and not eligible[pos]:
                    continue
                details.append(dict(formula=points[i]['formula'], group=int(groups[i]),
                                    actual=float(truth[i]), base=float(base[i]), adjusted=float(proposed[pos]),
                                    cover=float(cover[i]), neighbors=[
                                        dict(formula=points[j]['formula'], actual=float(truth[j]), cover=float(cover[j]))
                                        for j in neighbor_ids[pos]],
                                    added_absolute_error=float(abs(proposed[pos]-truth[i])-abs(base[i]-truth[i]))))
    def metrics(p):
        err = abs(p-truth)
        return dict(group_macro_mae=float(np.mean([err[groups==g].mean() for g in np.unique(groups)])),
                    mae=float(err.mean()), positive_mape=float(100*np.mean(err[truth>0]/truth[truth>0])),
                    worst_underestimate=float(np.max(truth-p)),
                    caps={str(c): dict(false_accept=int(np.sum((p<=c)&(truth>c))),
                                       false_reject=int(np.sum((p>c)&(truth<=c)))) for c in (32,64,128)})
    assert all(np.array_equal(base<=c, pred<=c) for c in (32,64,128))
    result = dict(revision=REVISION, scope='Consumed grouped development folds', cases=len(points),
                groups=len(np.unique(groups)), columns=x.shape[1], baseline=metrics(base), retrieval=metrics(pred))
    if size_adjusted:
        details.sort(key=lambda r: r['added_absolute_error'], reverse=True)
        result.update(size_column='original_greedy_lut4_cover', worst_cases=details[:5],
                      improved_cases=int(np.sum(abs(pred-truth)<abs(base-truth))),
                      worsened_cases=int(np.sum(abs(pred-truth)>abs(base-truth))))
    if match_width:
        result.update(changed_rows=int(np.count_nonzero(pred != base)),
                      single_multiply_rows=int(np.sum(width_keys != '')))
    if match_topology or match_width:
        result['eligible_rows'] = int(active.sum())
        result['eligible_groups'] = len(np.unique(groups[active]))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--size-adjusted', action='store_true')
    parser.add_argument('--matched-topology', action='store_true', help='Use size adjustment and require five matching operator trees')
    parser.add_argument('--matched-width', action='store_true', help='Match one multiply by opcode and interpreted operand widths')
    parser.add_argument('--upward-only', action='store_true', help='Evaluate the frozen one-sided width correction')
    args = parser.parse_args()
    print(json.dumps(compare(args.size_adjusted or args.matched_topology or args.matched_width or args.upward_only, args.matched_topology, args.matched_width or args.upward_only, args.upward_only), indent=2))
