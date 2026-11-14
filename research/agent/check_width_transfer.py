"""Replay the fixed width-matching rule on three previously published panels."""
import argparse
import json
import subprocess
from io import BytesIO

import numpy as np
from scipy.spatial.distance import cdist

from circuit_neighbors import operand_key
from retrieve import ROOT, REVISION, git


def read(path):
    return json.loads(git('show', f'{REVISION}:{path}'))


def compute(upward_only=False, repair=None):
    folder = 'results/feature-comparison'
    columns = read(f'{folder}/columns.json')
    train_rows = read(f'{folder}/rows.json')
    with np.load(BytesIO(subprocess.check_output(
            ['git', 'show', f'{REVISION}:{folder}/inputs.npz'], cwd=ROOT))) as saved:
        raw, labels = saved['x'], saved['y']
    assert np.array_equal(labels, [r['lut4_count'] for r in train_rows])
    keys = np.array([operand_key(r['formula']) for r in train_rows])
    train = np.log1p(raw)
    scale = train.std(axis=0)
    scale[scale == 0] = 1
    cover = columns.index('original_greedy_lut4_cover')
    panels = {}
    for panel in ('research-baselines', 'application-transfer', 'arithmetic-stress'):
        features = read(f'results/{panel}/features.json')
        rows = read(f'results/{panel}/observations.json')['rows']
        source_columns = features['columns']
        assert len(set(source_columns)) == len(columns) == len(source_columns)
        order = [source_columns.index(name) for name in columns]
        assert [r['formula'] for r in features['records']] == [r['formula'] for r in rows]
        changed = []
        base = np.array([r['predictions']['base'] for r in rows])
        pred = base.copy()
        for i, row in enumerate(rows):
            key = operand_key(row['formula'])
            ids = np.flatnonzero(keys == key)
            if not key or len(ids) < 5:
                continue
            query = np.array(features['records'][i]['values'])[order]
            distances = cdist(np.log1p(query[None, :])/scale, train[ids]/scale)[0]
            neighbors = ids[np.argsort(distances, kind='stable')[:5]]
            adjusted = labels[neighbors]*(1+query[cover])/(1+raw[neighbors, cover])
            point = .8*base[i] + .2*np.median(adjusted)
            for cap in (32, 64, 128):
                point = min(point, cap) if base[i] <= cap else max(point, np.nextafter(float(cap), np.inf))
            if upward_only:
                point = max(base[i], point)
            if repair == 'unanimous' and not np.all(adjusted > base[i]):
                point = base[i]
            elif repair == 'half_step':
                point = base[i] + .5*(point-base[i])
            pred[i] = point
            if point != base[i]:
                changed.append(i)
        truth = np.array([r['measured_lut4'] for r in rows])
        assert all(np.array_equal(pred<=c, base<=c) for c in (32, 64, 128))
        def scores(p):
            return dict(pooled_mae=float(np.mean(abs(p-truth))),
                        worst_underestimate=float(np.max(truth-p)))
        panels[panel] = dict(count=len(rows), changed=changed, base=scores(base), width=scores(pred))
    return dict(revision=REVISION, panels=panels)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upward-only', action='store_true')
    print(json.dumps(compute(parser.parse_args().upward_only), indent=2))
