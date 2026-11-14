"""Fresh broad-constant validation of the frozen carry-prefix hypothesis."""
import argparse
from hashlib import sha256
import json
import subprocess
import reverse_sub_coverage as trial
from reverse_sub_bit_model import features,predict_one
SOURCE=trial.OUT
trial.OUT=trial.HERE/'reverse-bit-validation';trial.WORK=trial.ROOT/'generated/reverse-bit-validation'
trial.trial.OUT=trial.OUT;trial.trial.WORK=trial.WORK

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
    previous=json.loads((SOURCE/'plan.json').read_text())
    constants=[-128,256,536870912,1073741823]
    forms=[pattern.format(k) for pattern in previous['patterns'] for k in constants]
    if any(normalized(f) in history for f in forms):raise ValueError('Prescribed sample is not novel; do not silently replace')
    if not all(features(f) is not None for f in forms):raise ValueError('Sample outside declared expert scope')
    trial.OUT.mkdir(exist_ok=True)
    modelraw=(trial.HERE/'reverse-sub-bit-model/model.json').read_bytes();model=json.loads(modelraw)
    expert=(trial.HERE/'reverse_sub_bit_model.py').read_bytes()
    if sha256(expert).hexdigest()!=model['implementation_sha256']:raise ValueError('Expert implementation changed')
    trial.save('plan.json',dict(train=previous['train'],test=forms,patterns=previous['patterns'],constants=constants,history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=trial.ROOT,text=True).strip(),history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),model_sha256=sha256(modelraw).hexdigest(),expert_sha256=sha256(expert).hexdigest(),selection='Fixed negative even, positive even, high-bit and long trailing-one constants across all4 supported forms, before predictions/labels',budget=dict(forest_fits=2,linear_fits=0,workers=1,new_labels=16),scope='Fresh broad-constant synthetic test of existing declared scope; not new application evidence',gate='All pooled/subgroup errors, tails and cap32/64/128 errors no worse than coverage forest; preserve original baseline comparison.'))
    for name in ('train.json',):
        with (trial.OUT/name).open('xb') as f:f.write((SOURCE/name).read_bytes())
    with (trial.OUT/'model.json').open('xb') as f:f.write(modelraw)
    with (trial.OUT/'expert.py').open('xb') as f:f.write(expert)

def freeze():
    trial.freeze()
    if trial.read('consumed-replay.json')!=json.loads((SOURCE/'consumed-replay.json').read_text()):raise ValueError('Frozen forest replay mismatch')
    f=trial.read('packed-freeze.json');model=trial.read('model.json');plan=trial.read('plan.json')
    if sha256((trial.HERE/'reverse_sub_bit_model.py').read_bytes()).hexdigest()!=plan['expert_sha256']:raise ValueError('Expert changed')
    f['predictions']['bit_model']=[predict_one(form,model,p) for form,p in zip(f['formulas'],f['predictions']['coverage'],strict=True)]
    f['source_sha256'].update({'model.json':plan['model_sha256'],'expert.py':plan['expert_sha256']})
    (trial.OUT/'packed-freeze.json').rename(trial.OUT/'forest-freeze.json');trial.save('packed-freeze.json',f)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','test']);a=p.parse_args()
    {'prepare':prepare,'freeze':freeze,'test':trial.trial.validation}[a.stage]()
