"""Replay published batches and two more random seeds; audit paired cap errors."""
from io import BytesIO
import json
import subprocess
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor

from acquisition_trial import metrics, predict, read, ROOT, REVISION
from retrieve import git

BATCH_REVISION = '85eab74e'


def run():
    folder = 'results/feature-comparison'
    rows = read(f'{folder}/predictions.json')
    columns = read(f'{folder}/columns.json')
    with np.load(BytesIO(subprocess.check_output(['git','show',f'{REVISION}:{folder}/inputs.npz'],cwd=ROOT))) as data:
        x = data['x'][:,[columns.index(c) for c in predict.runtime.mapping_columns()]]
        y = data['y']
    assert np.array_equal(y,[r['actual_lut4'] for r in rows])
    groups = np.array([r['group'] for r in rows])
    fold = np.array([r['validation_fold'] for r in rows])
    zero = np.array([r['original_zero_override'] for r in rows])
    prior = {arm:json.loads(git('show',f'{BATCH_REVISION}:research/agent/{file}-trial.json'))
             for arm,file in [('diverse','diverse'),('random','acquisition')]}
    points = {arm:np.full(len(y),np.nan) for arm in ('diverse','random','seed1416','seed2416')}
    choices = []
    for i in range(5):
        pool_fold = (i+1)%5
        pool = np.flatnonzero(fold==pool_fold)
        train = np.flatnonzero((fold!=i)&(fold!=pool_fold))
        test = np.flatnonzero(fold==i)
        indices = {arm:np.asarray(record['folds'][i]['choices'][arm]) for arm,record in prior.items()}
        for seed in (1416,2416):
            indices[f'seed{seed}'] = np.random.default_rng(seed+i).choice(pool,16,replace=False)
        for arm, batch in indices.items():
            assert len(set(batch))==16 and set(batch)<=set(pool)
            ids = np.sort(np.r_[train,batch])
            assert set(groups[ids]).isdisjoint(groups[test])
            forest = ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(x[ids],y[ids])
            p = forest.predict(x[test])
            p[zero[test]] = 0
            points[arm][test] = p
        choices.append({arm:batch.tolist() for arm,batch in indices.items()})
    assert all(np.isfinite(p).all() for p in points.values())
    scores={arm:metrics(y,p,groups) for arm,p in points.items()}
    for arm,record in prior.items():
        assert json.loads(json.dumps(scores[arm])) == record['metrics'][arm]
    transitions={}
    for arm in ('random','seed1416','seed2416'):
        events=[]
        for cap in (32,64,128):
            a,b=points[arm]<=cap,points['diverse']<=cap
            for j in np.flatnonzero(a!=b):
                events.append(dict(row=int(j), formula=rows[j]['formula'], cap=cap,
                                   actual=float(y[j]), random=float(points[arm][j]),
                                   diverse=float(points['diverse'][j]),
                                   transition='fixed' if b[j]==(y[j]<=cap) else 'introduced',
                                   error_type='false_accept' if y[j]>cap else 'false_reject'))
        transitions[arm]=events
    return dict(data_revision=REVISION,batch_revision=BATCH_REVISION, fits=20, choices=choices,
                metrics=scores,transitions=transitions)


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
