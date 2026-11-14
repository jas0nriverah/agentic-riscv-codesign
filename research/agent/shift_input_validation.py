"""Prospective test of the existing expert on swapped and shared operands."""
import argparse
from hashlib import sha256
import json
import shift_coverage as trial
from shift_expert import route,applies
trial.OUT=trial.HERE/'shift-input-validation';trial.WORK=trial.ROOT/'generated/shift-input-validation'
trial.native.trial.OUT=trial.OUT;trial.native.trial.WORK=trial.WORK

def prepare():
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(trial.normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['srl(in1,addi(in0,{}))','sra(in1,addi(in0,{}))','sll(in0,addi(in0,{}))','sra(in0,addi(in0,{}))']
    forms=[]
    for pattern in patterns:
        choices=[pattern.format(k) for k in range(2050,2082)]
        choices=[f for f in choices if trial.normalized(f) not in history][:4]
        if len(choices)!=4:raise ValueError('Insufficient unseen normalized candidates')
        forms.extend(choices)
    trial.save('plan.json',dict(formulas=forms,exclude_fitted_residues=[2,21,24,31],fits=2,workers=1,target_measurements=16,scope='Swapped-input and shared-input variants admitted by the existing expert; four related groups, not application transfer',gate='No fresh subgroup MAE or cap error-count regression versus control',expert_sha256=sha256((trial.HERE/'shift_expert.py').read_bytes()).hexdigest(),applicability=[applies(f) for f in forms]))

def freeze():
    trial.freeze()
    path=trial.OUT/'packed-freeze.json';path.rename(trial.OUT/'component-freeze.json')
    f=json.loads((trial.OUT/'component-freeze.json').read_text())
    f['predictions']['routed']=route(f['formulas'],f['predictions']['control'],f['predictions']['coverage'])
    f['expert_sha256']=sha256((trial.HERE/'shift_expert.py').read_bytes()).hexdigest()
    trial.save('packed-freeze.json',f)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','freeze','test']);s=p.parse_args().stage
    {'prepare':prepare,'freeze':freeze,'test':trial.native.measure}[s]()
