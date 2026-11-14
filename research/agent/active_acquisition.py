"""Bounded label-free disagreement selection stratified by structure and shift range."""
import argparse
from hashlib import sha256
import json
import random
import arithmetic_packed as trial
SOURCE=trial.HERE/'arithmetic-packed'
trial.OUT=trial.HERE/'active-acquisition';trial.WORK=trial.ROOT/'generated/active-acquisition'
trial.native.trial.OUT=trial.OUT;trial.native.trial.WORK=trial.WORK
PATTERNS=['add(slli(add(in0,in1),{s}),addi(in1,{k}))','sub(slli(sub(in0,in1),{s}),addi(in1,{k}))','sub(slli(add(in0,in1),{s}),xor(in0,addi(in1,{k})))','sub(addi(in0,{k}),srai(in1,{s}))']

def choose(rows,predictions):
    if len(rows)!=len(predictions['control']) or len(rows)!=len(predictions['coverage']):raise ValueError('Length mismatch')
    groups={}
    for i,r in enumerate(rows):
        key=(r['pattern'],(r['shift']-1)//8)
        score=abs(predictions['control'][i]-predictions['coverage'][i])
        groups.setdefault(key,[]).append(dict(**r,disagreement=score,control=predictions['control'][i],coverage=predictions['coverage'][i]))
    if len(groups)!=16:raise ValueError('Require four patterns by four shift bins')
    return [sorted(group,key=lambda r:(-r['disagreement'],r['formula']))[0] for _,group in sorted(groups.items())]

def prepare():
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(trial.predict.parse_formula(v).canonical())
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    pool=[dict(formula=pattern.format(s=s,k=1701+2*s),pattern=i,shift=s) for i,pattern in enumerate(PATTERNS) for s in range(1,32,2)]
    reserved=[dict(formula=pattern.format(s=s,k=1901+2*s),pattern=i,shift=s) for i,pattern in enumerate(PATTERNS) for s in (4,12,20,28)]
    forms=[r['formula'] for r in pool+reserved]
    assert len(forms)==len(set(forms))==80 and not set(forms)&history
    train=json.loads((SOURCE/'plan.json').read_text())['train']
    trial.save('plan.json',dict(train=train,test=[r['formula'] for r in pool],pool=pool,reserved_validation=reserved,scope='Acquisition pool only, not validation; reserved formulas excluded from selection',fits=2,workers=1,acquisition_budget=16,selection='Max absolute control/coverage disagreement per pattern and 8-bit shift interval; formula tie break',history_size=len(history)))
    with (trial.OUT/'train.json').open('xb') as f:f.write((SOURCE/'train.json').read_bytes())

def select():
    plan=trial.read('plan.json');freeze=trial.read('packed-freeze.json')
    if freeze['formulas']!=[r['formula'] for r in plan['pool']]:raise ValueError('Prediction identity mismatch')
    selected=choose(plan['pool'],freeze['predictions'])
    assert not {r['formula'] for r in selected}&{r['formula'] for r in plan['reserved_validation']}
    trial.save('selection.json',dict(selected=selected,freeze_sha256=sha256((trial.OUT/'packed-freeze.json').read_bytes()).hexdigest(),scope='Label-free fixed heuristic; disagreement is not calibrated uncertainty; acquisition advantage requires a matched random-selection comparator'))

def random_control():
    plan=trial.read('plan.json');groups={}
    for r in plan['pool']:groups.setdefault((r['pattern'],(r['shift']-1)//8),[]).append(r)
    rng=random.Random(20261114)
    rows=[rng.choice(sorted(g,key=lambda r:r['formula'])) for _,g in sorted(groups.items())]
    selected=trial.read('selection.json')['selected']
    unique={r['formula'] for r in rows+selected}
    trial.save('random-control.json',dict(seed=20261114,selected=rows,overlap_with_disagreement=len(rows)+len(selected)-len(unique),unique_acquisition_measurements=len(unique),reserved_validation_measurements=16,scope='Single matched stratified-random control, not repeated-seed evidence; fixed before target labels'))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','predict','select','random']);s=p.parse_args().stage
    {'prepare':prepare,'predict':trial.freeze,'select':select,'random':random_control}[s]()
