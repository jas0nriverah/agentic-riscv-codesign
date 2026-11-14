"""Prospective transfer of previously measured residuals to four OR compositions."""
import argparse
import json
from pathlib import Path
from statistics import mean

from calibration_gate import ROOT, correct, measure, predict, read
from predict_calibrated import settings

OUT=Path(__file__).resolve().parent/'operator-transfer-pilot'
WORK=ROOT/'generated/operator-transfer-pilot'
# Four ordered compositions, each with four parameter values. Sources are
# fixed by operation structure before any new feature extraction or labels.
TRIALS=[
    ('mul(or(in0,in1),addi(0,{}))',[175,191,207,223],['xor_then_constmul']),
    ('or(mul(in0,addi(0,{})),in1)',[175,191,207,223],['constmul_then_xor']),
    ('sub(srai(or(in0,in1),{}),srai(in1,31))',[1,3,5,7],['xor_signed_shift','and_signed_shift']),
    ('sub(srai(or(in0,in1),{}),srai(in0,31))',[9,11,13,15],['xor_signed_shift','and_signed_shift']),
]


def freeze():
    history=set(read('results/control-sharing-coverage-data/historical-formulas.json'))
    for path in ('control-sharing-coverage-data/candidates','control-sharing-coverage-validation/pool-candidates',
                 'feature-comparison/rows','arithmetic-stress/candidates','research-baselines/candidates','application-transfer/candidates'):
        history.update(r['formula'] for r in read('results/'+path+'.json'))
    for name in ('queue-pilot','template-pilot','calibration-gate-pilot','frozen-weight-pilot'):
        history.update(json.loads((OUT.parent/name/'freeze.json').read_text())['formulas'])
    history.update(r['formula'] for r in json.loads((OUT.parent/'envelope-audit/outcome.json').read_text())['results'])
    revised=[]
    skipped=[]
    for pattern,values,refs in TRIALS:
        candidates=list(dict.fromkeys(values+list(range(239,1024,16) if 'mul' in pattern else range(1,31))))
        allowed=[]
        for value in candidates:
            if pattern.format(value) in history:
                skipped.append(pattern.format(value))
            else:
                allowed.append(value)
            if len(allowed)==4:
                break
        revised.append((pattern,allowed,refs))
    formulas=[pattern.format(v) for pattern,values,_ in revised for v in values]
    if len(set(formulas))!=16 or history.intersection(formulas):
        raise ValueError('Exact formula overlap')
    rows=[dict(formula=f) for f in formulas]
    model=predict.load('base')
    x,_=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=model.frozen_tool).matrix(rows,workers=1)
    base=[r['predicted_lut4'] for r in model.predict_features(rows,x)]
    constrained=[]
    for b,refs in zip(base,[refs for _,values,refs in revised for _ in values],strict=True):
        constrained.append(mean(b+w*(correct(b,off)-b) for off,w in (settings()[r] for r in refs)))
    OUT.mkdir(exist_ok=True)
    with (OUT/'freeze.json').open('x') as f:
        json.dump(dict(formulas=formulas,base=base,constrained=constrained,trial_specs=revised,excluded_history_matches=skipped,
                       history_size=len(history),tool=model.frozen_tool),f,indent=2)
        f.write('\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    if parser.parse_args().stage=='freeze':
        freeze()
    else:
        measure(OUT,WORK,('base','constrained'),20261118)
