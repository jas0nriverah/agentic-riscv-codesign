"""Replay saved linear models and expose training-range extrapolation."""
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent

def audit():
    corpus=json.loads((HERE/'prelut-development-corpus/outcome.json').read_text())
    outcome=json.loads((HERE/'prelut-ridge-comparison/outcome.json').read_text())
    rows=corpus['rows'];x=np.asarray([r['compact'][:8] for r in rows]);result={}
    for axis,record in outcome['results'].items():
        p=np.full(len(rows),np.nan);diagnostics=[]
        for model in record['models']:
            train=model['train'];test=model['test'];weights=np.asarray(model['coefficients'])/model['scale']
            raw=(x[test]-model['mean'])/model['scale']@np.asarray(model['coefficients'])+model['intercept']
            p[test]=np.maximum(0,raw)
            low=x[train].min(axis=0);high=x[train].max(axis=0)
            outside=(x[test]<low)|(x[test]>high)
            diagnostics.append(dict(test=test,training_min=low.tolist(),training_max=high.tolist(),
                test_min=x[test].min(axis=0).tolist(),test_max=x[test].max(axis=0).tolist(),
                unscaled_coefficients=dict(zip(corpus['columns'][:8],weights.tolist())),
                outside_training_range_rows=int(outside.any(axis=1).sum()),negative_raw_predictions=int(sum(raw<0))))
        expected=record['arms']['ridge']['predictions']
        if not np.allclose(p,expected,rtol=0,atol=1e-12):raise ValueError('Prediction replay mismatch')
        failures={arm:[metric for metric,value in data['metrics'].items()
                       if value>record['arms']['forest']['metrics'][metric]]
                  for arm,data in record['arms'].items() if arm!='forest'}
        result[axis]=dict(replay_verified=True,fold_diagnostics=diagnostics,regressions=failures)
    return dict(decision='reject_both_linear_arms',scope='Consumed development diagnostic; coordinate range is not a calibrated OOD detector.',results=result)

if __name__=='__main__':print(json.dumps(audit(),indent=2))
