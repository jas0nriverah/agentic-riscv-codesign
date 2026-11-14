"""Prospective changed-composition test of the unchanged arithmetic coverage model."""
import argparse
from hashlib import sha256
import json
import arithmetic_packed as trial

SOURCE=trial.HERE/'arithmetic-packed'
trial.OUT=trial.HERE/'arithmetic-transfer';trial.WORK=trial.ROOT/'generated/arithmetic-transfer'
trial.native.trial.OUT=trial.OUT;trial.native.trial.WORK=trial.WORK


def prepare():
    history=set()
    def collect(value):
        if isinstance(value,str) and '(' in value:
            try:history.add(trial.predict.parse_formula(value).canonical())
            except ValueError:pass
        elif isinstance(value,list):
            for v in value:collect(v)
        elif isinstance(value,dict):
            for v in value.values():collect(v)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['add(slli(add(in0,in1),{s}),addi(in1,{k}))',
              'sub(slli(sub(in0,in1),{s}),addi(in1,{k}))',
              'sub(slli(add(in0,in1),{s}),xor(in0,in1))',
              'sub(addi(in0,{k}),srai(in1,{s}))']
    test=[]
    for pattern in patterns:
        choices=[pattern.format(s=s,k=941+14*s) for s in (2,4,6,8,10,12,14,16)]
        choices=[f for f in choices if f not in history][:4]
        assert len(choices)==4;test.extend(choices)
    train=json.loads((SOURCE/'plan.json').read_text())['train']
    assert len(set(test))==16 and not set(test)&(history|set(train))
    trial.save('plan.json',dict(train=train,test=test,fits=2,workers=1,target_measurements=16,history_size=len(history),history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),source_training_sha256=sha256((SOURCE/'train.json').read_bytes()).hexdigest(),scope='Changed arithmetic compositions; same fitted populations and fixed estimator, related synthetic circuits not application transfer',gate='Require aggregate and all four subgroup MAE nonregression and no higher cap32/64/128 false-accept or false-reject counts'))
    with (trial.OUT/'train.json').open('xb') as f:f.write((SOURCE/'train.json').read_bytes())


def freeze():
    trial.freeze()
    assert (trial.OUT/'consumed-replay.json').read_bytes()==(SOURCE/'consumed-replay.json').read_bytes()
    print('Both models exactly replay their previous consumed-panel predictions.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','freeze','test']);s=p.parse_args().stage
    {'prepare':prepare,'freeze':freeze,'test':trial.native.measure}[s]()
