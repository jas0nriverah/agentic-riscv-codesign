"""Fresh structural transfer and arithmetic controls for the fixed carry-coverage intervention."""
import argparse
import json
import shutil
import carry_coverage as trial

SOURCE=trial.OUT
trial.OUT=SOURCE.parent/'carry-transfer'
trial.WORK=trial.ROOT/'generated/carry-transfer'
PATTERNS=[
    'xor(sltiu(addi(in0,{}),3),sltiu(in1,2))',
    'and(slti(addi(in0,{}),0),slti(in1,0))',
    'sub(slli(addi(in0,{}),2),in1)',
    'add(xor(in0,in1),addi(in1,{}))',
]

def prepare():
    prior=json.loads((SOURCE/'plan.json').read_text())
    history=set(trial.read('results/control-sharing-coverage-data/historical-formulas.json'))
    history.update(r['formula'] for r in trial.read('results/feature-comparison/rows.json'))
    for p in SOURCE.parent.glob('*/freeze.json'):
        history.update(json.loads(p.read_text()).get('formulas',[]))
    history.update(prior['train'])
    forms=[]
    for pattern in PATTERNS:
        choices=[pattern.format(k) for k in range(211,1024,8) if pattern.format(k) not in history][:4]
        assert len(choices)==4
        forms.extend(choices)
    trial.save('plan.json',dict(train=prior['train'],test=forms,scope='Two changed comparison templates and two arithmetic controls; fixed existing training labels',fits=2,workers=1,caps=[32,64,128],history_size=len(history),training_source='research/agent/carry-coverage/train.json'))
    with (trial.OUT/'train.json').open('xb') as dest:
        dest.write((SOURCE/'train.json').read_bytes())

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['prepare','freeze','test'])
    stage=parser.parse_args().stage
    if stage=='prepare': prepare()
    elif stage=='freeze': trial.freeze()
    else: trial.evaluate()
