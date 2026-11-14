"""Post-hoc fixed combination diagnostics; all QOI labels are already consumed."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent

def run():
    source={name:json.loads((HERE/path).read_text()) for name,path in {
        'packed':'packed-baseline/outcome.json','reference':'carry-qoi/freeze.json','truth':'qoi-packing/outcome.json'}.items()}
    p,r,t=(source[k] for k in ('packed','reference','truth'))
    assert p['formulas']==r['formulas']==[row['formula'] for row in t['rows']]
    base=np.maximum(r['lut_predictions'],r['predictions']['routed']); direct=np.array(p['predictions'])
    y=np.array([row['packed_logic_cells'] for row in t['rows']])
    predictions={'resource_surrogate':base,'direct':direct,'equal_average':(base+direct)/2,'upward_only':np.maximum(base,direct)}
    output={}
    for name,values in predictions.items():
        caps={}
        for cap in (32,64,128):
            fa=(values<=cap)&(y>cap); fr=(values>cap)&(y<=cap)
            oldfa=(base<=cap)&(y>cap); oldfr=(base>cap)&(y<=cap)
            caps[cap]=dict(false_accept=int(sum(fa)),false_reject=int(sum(fr)),
                          new_false_accept_indices=np.flatnonzero(fa&~oldfa).tolist(),
                          new_false_reject_indices=np.flatnonzero(fr&~oldfr).tolist(),
                          fixed_false_accept_indices=np.flatnonzero(oldfa&~fa).tolist())
        output[name]=dict(mae=float(abs(values-y).mean()),worst_under=float(max(0,max(y-values))),
                          worst_over=float(max(0,max(values-y))),caps=caps,
                          improved_cases=int(sum(abs(values-y)<abs(base-y)-1e-12)),
                          worsened_cases=int(sum(abs(values-y)>abs(base-y)+1e-12)))
    return dict(scope='Post-hoc consumed-QOI diagnostic with two fixed combinations. No tuning sweep or independent evaluation.',
                source_sha256={path:sha256((HERE/path).read_bytes()).hexdigest() for path in ('packed-baseline/outcome.json','carry-qoi/freeze.json','qoi-packing/outcome.json')},
                metrics=output,predictions={k:v.tolist() for k,v in predictions.items()},formulas=p['formulas'])

if __name__=='__main__': print(json.dumps(run(),indent=2))
