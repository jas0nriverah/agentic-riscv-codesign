"""Retrospective equal-label acquisition and matched refitting across programs."""
import json
import subprocess
from io import BytesIO
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from acquisition_trial import predict, read, ROOT, REVISION


def run():
    train='results/feature-comparison/'
    cols=read(train+'columns.json')
    fitrows=read(train+'rows.json')
    with np.load(BytesIO(subprocess.check_output(['git','show',f'{REVISION}:{train}inputs.npz'],cwd=ROOT))) as data:
        x=data['x'][:,[cols.index(c) for c in predict.runtime.mapping_columns()]]
        y=data['y']
    assert np.array_equal(y,[r['lut4_count'] for r in fitrows])
    prefix='results/application-transfer/'
    rows=read(prefix+'observations.json')['rows']
    candidates=read(prefix+'candidates.json')
    features=predict.matrix(candidates,read(prefix+'features.json'))
    app=features[:,predict.runtime.mapping_indices()]
    zeros=predict.runtime.v5.original_zero(features[:,:len(predict.runtime.v5.columns())])
    points=predict.load('base').predict_features(candidates,features)
    base=np.array([r['predicted_lut4'] for r in points])
    assert [r['formula'] for r in points]==[r['formula'] for r in rows]
    assert np.array_equal(base,[r['predictions']['base'] for r in rows])
    spread=np.array([r['tree_disagreement_lut4'] for r in points])
    measured=np.array([r['measured_lut4'] for r in rows])
    training={r['formula'] for r in fitrows}
    unseen=np.array([r['formula'] not in training for r in rows])
    def fit(extra):
        return ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(
            np.concatenate([x,app[extra]]),np.concatenate([y,measured[extra]]))
    control=fit(np.array([],dtype=int)).predict(app)
    control[zeros]=0
    programs=[]
    for number,program in enumerate(sorted({p for r in rows for p in r['programs']})):
        member=np.array([program in r['programs'] for r in rows])
        test=np.flatnonzero(unseen & member)
        pool=np.flatnonzero(unseen & ~member)
        if not len(test):
            programs.append(dict(program=program,count=0))
            continue
        choices={'disagreement':np.sort(pool[np.argsort(-spread[pool],kind='stable')[:16]]),
                 'random':np.sort(np.random.default_rng(710+number).choice(pool,16,replace=False))}
        arms={'base':base[test], 'refit_control':control[test]}
        for key,batch in choices.items():
            assert len(set(batch))==16 and not set(batch)&set(test)
            p=fit(batch).predict(app[test])
            p[zeros[test]]=0
            arms[key]=p
        truth=measured[test]
        def scores(p):
            return dict(mae=float(np.mean(abs(truth-p))),worst_under=float(max(0,np.max(truth-p))),
                        caps={str(c):[int(np.sum((p<=c)&(truth>c))),int(np.sum((p>c)&(truth<=c)))] for c in (32,64,128)})
        programs.append(dict(program=program,count=len(test),pool_size=len(pool),
                             acquired={k:[rows[i]['id'] for i in ids] for k,ids in choices.items()},
                             metrics={k:scores(p) for k,p in arms.items()},
                             predictions=[dict(id=rows[j]['id'],actual=float(truth[i]),
                                               **{k:float(p[i]) for k,p in arms.items()}) for i,j in enumerate(test)]))
    return dict(data_revision=REVISION,matched_refit_max_difference=float(np.max(abs(control-base))),
                programs=programs,macro_program_mae={k:float(np.mean([p['metrics'][k]['mae'] for p in programs if p['count']]))
                for k in ('base','refit_control','disagreement','random')})


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
