"""Bounded reverse-subtraction coverage following the consumed AES diagnosis."""
from hashlib import sha256
import json
import subprocess
import comparator_coverage as trial
trial.OUT=trial.HERE/'reverse-sub-coverage';trial.WORK=trial.ROOT/'generated/reverse-sub-coverage'

def prepare():
    from shift_coverage import normalized
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        if trial.OUT in p.parents:continue
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['sub(addi(0,{}),in0)','sub(addi(0,{}),slli(in0,1))','xor(sub(addi(0,{}),in0),in1)','sub(addi(0,{}),srli(in0,3))']
    constants=[-65,-33,-32,-31,-17,-15,-9,-8,-7,-3,-2,-1,1,2,3,7,8,9,15,17,31,32,33,65]
    train=[];test=[]
    for pattern in patterns:
        options=[pattern.format(k) for k in constants if normalized(pattern.format(k)) not in history]
        choices=sorted(options,key=lambda f:sha256(f.encode()).hexdigest())[:8]
        if len(choices)!=8:raise ValueError('Insufficient novel formulas')
        train.extend(choices[:4]);test.extend(choices[4:])
    if len(set(train+test))!=32:raise ValueError('Split overlap')
    trial.OUT.mkdir(exist_ok=True)
    trial.save('plan.json',dict(train=train,test=test,patterns=patterns,history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=trial.ROOT,text=True).strip(),history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),diagnosis_sha256=sha256((trial.HERE/'aes-feature-diagnosis/outcome.json').read_bytes()).hexdigest(),scope='Related synthetic parameter/composition coverage, not new independent application transfer. AES formula excluded and AES/heatshrink labels retained only for consumed replay.',selection='First8 normalized-new formulas by SHA256 per prescribed shape; first4 train and last4 validation; no prediction or label selection',budget=dict(fits=2,training_labels=16,validation_labels=16,workers=1),models='Original1937 vs added16=1953; same217 features and300-tree parameters',gate='All fresh pooled/subgroup MAE, both tails and cap32/64/128 false accepts/rejects no worse; inspect all consumed application endpoints. Freeze predictions before labels.'))

def train():
    trial.measure_training();o=trial.read('training.json')
    trial.save('train.json',dict(packed_labels=[r['packed_logic_cells'] for r in o['training']],training_sha256=sha256((trial.OUT/'training.json').read_bytes()).hexdigest()))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','train']);a=p.parse_args()
    {'prepare':prepare,'train':train}[a.stage]()
