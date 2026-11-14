"""Expose linear terms and residuals without turning labels into a correction."""
import json
from pathlib import Path
from hashlib import sha256
import joblib
import numpy as np
HERE=Path(__file__).resolve().parent;OUT=HERE/'lut-semantic-diagnosis'

def run():
    raw=(OUT/'outcome.json').read_bytes();d=json.loads(raw)
    modelpath=HERE/'chained-add-coverage/models.joblib';m=joblib.load(modelpath)['positive'];scale=m[0];ridge=m[1]
    coefficient=ridge.coef_/scale.scale_;intercept=float(ridge.intercept_-(scale.mean_/scale.scale_)@ridge.coef_)
    rows=[]
    for r in d['rows']:
        if r['role']!='commuted-add-boundary':continue
        contributions=np.asarray(r['original'])*coefficient
        if not np.isclose(intercept+sum(contributions),r['linear'],rtol=0,atol=1e-10):raise ValueError('Decomposition mismatch')
        rows.append(dict(formula=r['formula'],label=r['label'],intercept=intercept,linear_contributions=contributions.tolist(),linear=r['linear'],residual=r['residual'],prediction=r['prediction'],error=r['error']))
    result=dict(source_sha256=sha256(raw).hexdigest(),model_sha256=sha256(modelpath.read_bytes()).hexdigest(),raw_feature_coefficients=coefficient.tolist(),raw_intercept=intercept,rows=rows,scope='Post-hoc algebraic attribution; neither causal proof nor a fitted correction. No accuracy improvement claimed.')
    with (OUT/'components.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')

if __name__=='__main__':run()
