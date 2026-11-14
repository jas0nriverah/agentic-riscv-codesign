"""Evaluate out-of-program error ranking on application circuits absent from training."""
import json
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from tree_disagreement import predict, read, REVISION


def main():
    prefix='results/application-transfer/'
    candidates=read(prefix+'candidates.json')
    rows=read(prefix+'observations.json')['rows']
    x=predict.matrix(candidates,read(prefix+'features.json'))
    points=predict.load('base').predict_features(candidates,x)
    training={r['formula'] for r in read('results/feature-comparison/rows.json')}
    assert [r['formula'] for r in rows]==[r['formula'] for r in points]
    base=np.array([p['predicted_lut4'] for p in points])
    assert np.array_equal(base,[r['predictions']['base'] for r in rows])
    spread=np.array([p['tree_disagreement_lut4'] for p in points])
    features=np.log1p(np.column_stack((base,spread,[p['outside_training_feature_ranges'] for p in points])))
    y=np.array([r['measured_lut4'] for r in rows])
    errors=abs(y-base)
    unseen=np.array([r['formula'] not in training for r in rows])
    results=[]
    for program in sorted({p for r in rows for p in r['programs']}):
        member=np.array([program in r['programs'] for r in rows])
        train=np.flatnonzero(unseen & ~member)
        test=np.flatnonzero(unseen & member)
        budget=len(test)//10
        if not budget:
            results.append(dict(program=program,available=len(test),budget=0))
            continue
        estimator=make_pipeline(StandardScaler(), Ridge(alpha=1.0))
        estimator.fit(features[train],np.log1p(errors[train]))
        scores={'ridge':estimator.predict(features[test]), 'spread':spread[test], 'area':base[test]}
        strategies={}
        for key,score in scores.items():
            chosen=test[np.argsort(-score,kind='stable')[:budget]]
            strategies[key]=dict(ids=[rows[i]['id'] for i in chosen],error_sum=float(errors[chosen].sum()))
        results.append(dict(program=program,available=len(test),budget=budget,total_error=float(errors[test].sum()),
                            random_expected_error_sum=float(errors[test].sum()*budget/len(test)),strategies=strategies))
    ids=np.flatnonzero(unseen)
    worst=ids[np.argsort(-errors[ids],kind='stable')[:10]]
    return dict(revision=REVISION,unique_unmatched=len(ids),unique_total_error=float(errors[ids].sum()),
                worst=[dict(formula=rows[i]['formula'],programs=rows[i]['programs'],measured=float(y[i]),
                            predicted=float(base[i]),error=float(errors[i])) for i in worst],programs=results)


if __name__=='__main__':
    print(json.dumps(main(),indent=2))
