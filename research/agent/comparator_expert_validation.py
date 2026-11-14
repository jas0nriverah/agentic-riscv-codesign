"""Fresh fixed-rule validation; no post-label route changes."""
import argparse
from hashlib import sha256
import json
import subprocess
from pathlib import Path
import comparator_refinement as trial
from comparator_expert import route,applies
SOURCE=trial.OUT
trial.OUT=trial.HERE/'comparator-expert-validation';trial.WORK=trial.ROOT/'generated/comparator-expert-validation'
trial.trial.OUT=trial.OUT;trial.trial.WORK=trial.WORK

def prepare():
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(trial.trial.base.normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        if trial.OUT in p.parents:continue
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['or(addi(in0,11),sltiu(sltiu(addi(in1,{}),3),1))','xor(addi(in0,19),sltiu(sltiu(addi(in1,{}),7),1))','or(addi(in1,11),sltiu(sltiu(addi(in0,{}),5),1))','xor(in0,sltiu(sltiu(addi(in1,{}),7),1))']
    forms=[]
    for pattern in patterns:
        options=[pattern.format(k) for k in range(6145,6209) if trial.trial.base.normalized(pattern.format(k)) not in history]
        selected=sorted(options,key=lambda f:sha256(f.encode()).hexdigest())[:4]
        if len(selected)!=4:raise ValueError('Insufficient fresh formulas')
        forms.extend(selected)
    plan=json.loads((SOURCE/'plan.json').read_text())
    plan.update(test=forms,patterns=patterns,scope='Fresh related composition validation of fixed structural router; not independent application evidence',budget=dict(fits=2,training_labels=0,validation_labels=16,workers=1),expert_sha256=sha256((trial.HERE/'comparator_expert.py').read_bytes()).hexdigest(),eligible=[applies(f) for f in forms],selection='First4 normalized-new formulas by SHA256 per declared group; no predictions or labels')
    plan['history_revision']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=trial.ROOT,text=True).strip()
    plan['history_sha256']=sha256('\n'.join(sorted(history)).encode()).hexdigest()
    trial.OUT.mkdir(exist_ok=True);trial.save('plan.json',plan)
    for name in ('train.json',):
        with (trial.OUT/name).open('xb') as f:f.write((SOURCE/name).read_bytes())
    with (trial.OUT/'expert.py').open('xb') as f:f.write((trial.HERE/'comparator_expert.py').read_bytes())

def freeze():
    trial.freeze()
    if trial.read('consumed-replay.json')!=json.loads((SOURCE/'consumed-replay.json').read_text()):raise ValueError('Fixed model replay differs')
    f=trial.read('packed-freeze.json');p=trial.read('plan.json')
    if sha256((trial.HERE/'comparator_expert.py').read_bytes()).hexdigest()!=p['expert_sha256']:raise ValueError('Expert changed')
    f['predictions']['routed']=route(f['formulas'],f['predictions']['control'],f['predictions']['coverage'])
    f['source_sha256']['expert.py']=p['expert_sha256']
    (trial.OUT/'packed-freeze.json').rename(trial.OUT/'component-freeze.json')
    trial.save('packed-freeze.json',f)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','test']);a=p.parse_args()
    {'prepare':prepare,'freeze':freeze,'test':trial.trial.validation}[a.stage]()
