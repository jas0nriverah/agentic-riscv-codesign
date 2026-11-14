"""Prospective exact-new parameter trial of previously fitted interpolation weights."""
import argparse
import json
from pathlib import Path
from calibration_gate import TEMPLATES, correct, predict, measure, ROOT, read
from retrieve import git

PARENT = '8fe2dd6d0a83cd9d907334242213e374654f452e'
OUT = Path(__file__).resolve().parent/'frozen-weight-pilot'
WORK = ROOT/'generated/frozen-weight-pilot'


def artifact(path):
    return json.loads(git('show',f'{PARENT}:research/agent/{path}'))


def freeze():
    history=set(read('results/control-sharing-coverage-data/historical-formulas.json'))
    for name in ('queue-pilot','template-pilot','calibration-gate-pilot'):
        history.update(artifact(name+'/freeze.json')['formulas'])
    for path in ('control-sharing-coverage-data/candidates','control-sharing-coverage-validation/pool-candidates',
                 'feature-comparison/rows','arithmetic-stress/candidates','research-baselines/candidates','application-transfer/candidates'):
        history.update(r['formula'] for r in read('results/'+path+'.json'))
    weights=artifact('constrained-calibration.json')['rules']
    rules=artifact('calibration-gate-pilot/freeze.json')['rules']
    formulas, names=[],[]
    for name,pattern in TEMPLATES.items():
        values=range(239,1024,16) if 'mul' in name else range(9,31,2)
        selected=[pattern.format(v) for v in values if pattern.format(v) not in history][:4]
        if len(selected)!=4: raise ValueError(name)
        formulas.extend(selected)
        names.extend([name]*4)
    model=predict.load('base')
    rows=[dict(formula=f) for f in formulas]
    x,_=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=model.frozen_tool).matrix(rows,workers=1)
    base=[r['predicted_lut4'] for r in model.predict_features(rows,x)]
    adjusted=[correct(b,rules[n]['offset']) for b,n in zip(base,names)]
    constrained=[b+weights[n]['weight']*(a-b) for n,b,a in zip(names,base,adjusted)]
    OUT.mkdir(exist_ok=True)
    with (OUT/'freeze.json').open('x') as f:
        json.dump(dict(parent=PARENT,formulas=formulas,templates=names,base=base,adjusted=adjusted,
                       constrained=constrained,history_size=len(history),tool=model.frozen_tool),f,indent=2)
        f.write('\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    if parser.parse_args().stage=='freeze':
        freeze()
    else:
        measure(OUT,WORK,('base','adjusted','constrained'),20261116)
