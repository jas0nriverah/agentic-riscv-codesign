"""Retrospective full-QOI stress test of the fixed carry routing intervention."""
from hashlib import sha256
import json
import numpy as np
import carry_coverage as trial
from carry_router import uses_comparison
from qoi_resources import audit

SOURCE=trial.OUT
trial.OUT=SOURCE.parent/'carry-qoi'
trial.WORK=trial.ROOT/'generated/carry-qoi'

def run():
    resources=audit()['rows']; train=json.loads((SOURCE/'plan.json').read_text())['train']
    trial.save('plan.json',dict(train=train,test=[r['formula'] for r in resources],
                              scope='Retrospective replay on consumed QOI application labels',fits=2))
    with (trial.OUT/'train.json').open('xb') as f: f.write((SOURCE/'train.json').read_bytes())
    trial.freeze(comparison_route=True)
    frozen=json.loads((trial.OUT/'freeze.json').read_text())
    old=json.loads((SOURCE.parent/'carry-baseline.json').read_text())['rows']
    assert [r['formula'] for r in old]==frozen['formulas']
    assert np.array_equal([r['predicted_carry'] for r in old],frozen['predictions']['control'])
    y=np.array([r['carry'] for r in resources]); lower=np.array([r['mapped_lc_lower_bound'] for r in resources])
    comparison=np.array([uses_comparison(r['formula']) for r in resources]); results={}
    for arm,seq in frozen['predictions'].items():
        p=np.array(seq); estimate=np.maximum(p,frozen['lut_predictions']); error=abs(p-y)
        cases={str(cap):dict(false_accept=np.flatnonzero((estimate<=cap)&(lower>cap)).tolist(),
                            false_reject=np.flatnonzero((estimate>cap)&(lower<=cap)).tolist()) for cap in (32,64,128)}
        results[arm]=dict(carry_mae=float(error.mean()),comparison_mae=float(error[comparison].mean()),
                         noncomparison_mae=float(error[~comparison].mean()),worst_under=float(max(0,max(y-p))),
                         caps={cap:{k:len(v) for k,v in row.items()} for cap,row in cases.items()},case_indices=cases)
    trial.save('outcome.json',dict(scope='Consumed-label application diagnostic; no fresh validation claim',
                                 metrics=results,comparison_count=int(sum(comparison)),rows=resources,
                                 control_reproduces_previous_predictions=True,
                                 freeze_sha256=sha256((trial.OUT/'freeze.json').read_bytes()).hexdigest()))
    print(json.dumps(results,indent=2))

if __name__=='__main__': run()
