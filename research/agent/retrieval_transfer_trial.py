"""Prospective stress panel for automatic source selection under operand reuse."""
import argparse
import json
from pathlib import Path

from calibration_gate import ROOT, measure, predict, read
from structural_retrieval import infer
from predict_calibrated import PARAMETERS

OUT = Path(__file__).resolve().parent/'retrieval-transfer-pilot'
WORK = ROOT/'generated/retrieval-transfer-pilot'
PATTERNS = [
    ('mul(and(in0,in1),addi(0,{}))','multiply'),
    ('xor(mul(in0,addi(0,{})),in0)','multiply'),
    ('sub(srai(xor(in1,in1),{}),srai(in1,31))','shift'),
    ('sub(srai(and(in0,in0),{}),srai(in1,31))','shift'),
]


def freeze(out=OUT, work=WORK, prior_gate=None):
    history=set(read('results/control-sharing-coverage-data/historical-formulas.json'))
    for path in ('control-sharing-coverage-data/candidates','control-sharing-coverage-validation/pool-candidates',
                 'feature-comparison/rows','arithmetic-stress/candidates','research-baselines/candidates','application-transfer/candidates'):
        history.update(r['formula'] for r in read('results/'+path+'.json'))
    for pilot in out.parent.glob('*/freeze.json'):
        history.update(json.loads(pilot.read_text()).get('formulas',[]))
    history.update(r['formula'] for r in json.loads((OUT.parent/'envelope-audit/outcome.json').read_text())['results'])
    formulas=[]
    for pattern,family in PATTERNS:
        candidates=[pattern.format(v) for v in PARAMETERS[family]]
        fresh=[f for f in candidates if f not in history][:4]
        if len(fresh)!=4:
            raise ValueError(f'Insufficient exact-new formulas for {pattern}')
        formulas.extend(fresh)
    model=predict.load('base')
    rows=[dict(formula=f) for f in formulas]
    x,_=predict.runtime.FeatureExtractor(work/'features',frozen_tool=model.frozen_tool).matrix(rows,workers=1)
    base=[r['predicted_lut4'] for r in model.predict_features(rows,x)]
    matches=[infer(f,b) for f,b in zip(formulas,base,strict=True)]
    extra = {}
    if prior_gate is not None:
        allowed, evidence = prior_gate
        extra = dict(allowed=allowed, prior_evidence=evidence,
                     guarded=[p if allowed[i//4] else base[i] for i,(_,p) in enumerate(matches)])
    out.mkdir(exist_ok=True)
    with (out/'freeze.json').open('x') as stream:
        json.dump(dict(formulas=formulas,base=base,sources=[s for s,_ in matches],
                       retrieved=[p for _,p in matches],tool=model.frozen_tool,
                       history_size=len(history),**extra),stream,indent=2)
        stream.write('\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    if parser.parse_args().stage=='freeze':
        freeze()
    else:
        measure(OUT,WORK,('base','retrieved'),20261119)
