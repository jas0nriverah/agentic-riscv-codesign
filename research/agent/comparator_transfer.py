"""Fresh changed-composition test of unchanged comparator-trained models."""
import argparse
from hashlib import sha256
import json
import subprocess
import comparator_coverage as trial
SOURCE=trial.OUT
trial.OUT=trial.base.HERE/'comparator-transfer'
trial.WORK=trial.base.ROOT/'generated/comparator-transfer'

def prepare():
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(trial.base.normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        if trial.OUT in p.parents:continue
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['or(in0,sltiu(sltiu(addi(in1,{}),5),1))',
              'xor(in0,sltiu(sltiu(addi(in1,{}),7),1))',
              'or(addi(in0,7),sltiu(sltiu(addi(in1,{}),3),1))',
              'and(in0,sltiu(sltiu(xori(in1,{}),3),1))']
    forms=[]
    for pattern in patterns:
        options=[pattern.format(k) for k in range(4097,4161) if trial.base.normalized(pattern.format(k)) not in history]
        if len(options)<4:raise ValueError('Not enough novel candidates')
        forms.extend(sorted(options,key=lambda f:sha256(f.encode()).hexdigest())[:4])
    if len(set(forms))!=16:raise ValueError('Duplicate validation formulas')
    prior=json.loads((SOURCE/'plan.json').read_text())
    trial.OUT.mkdir(exist_ok=True)
    trial.save('plan.json',dict(train=prior['train'],test=forms,patterns=patterns,
        source_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=trial.ROOT,text=True).strip(),
        training_sha256=sha256((SOURCE/'training.json').read_bytes()).hexdigest(),
        implementation_sha256=sha256((trial.HERE/'comparator_coverage.py').read_bytes()).hexdigest(),
        compute=dict(fits=2,workers=1,validation_synthesis=16,new_training_synthesis=0),
        selection='SHA256 order over prescribed new constants; no predictions or labels used',
        scope='Changed thresholds and input operations, synthetic non-IID compositions, not independent application validation',
        gate='No pooled or subgroup MAE or cap32/64/128 false-accept/reject regression; report tails and consumed regressions. No retraining changes or tuning.'))
    with (trial.OUT/'train.json').open('xb') as f:f.write((SOURCE/'train.json').read_bytes())

def freeze():
    plan=trial.read('plan.json')
    if sha256((SOURCE/'training.json').read_bytes()).hexdigest()!=plan['training_sha256']:raise ValueError('Training changed')
    if sha256((trial.HERE/'comparator_coverage.py').read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Implementation changed')
    trial.freeze()
    if trial.read('consumed-replay.json')!=json.loads((SOURCE/'consumed-replay.json').read_text()):raise ValueError('Fixed-model replay mismatch')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','test']);a=p.parse_args()
    {'prepare':prepare,'freeze':freeze,'test':trial.validation}[a.stage]()
