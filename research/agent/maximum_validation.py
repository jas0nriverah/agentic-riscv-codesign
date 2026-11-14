"""Prospective test of the fixed full/union maximum on new formulas."""
import argparse
import json
import packed_validation as native
from packed_union import run

native.trial.OUT=native.HERE/'maximum-validation'
native.trial.WORK=native.trial.ROOT/'generated/maximum-validation'
PATTERNS=['or(in0,sltiu(sltiu(addi(in1,{}),2),1))','add(slli(sub(in0,in1),2),addi(in1,{}))',
          'sub(in0,srai(in1,{}))','xor(in0,andi(in1,{}))']

def prepare():
    history=set(native.trial.read('results/control-sharing-coverage-data/historical-formulas.json'))
    history.update(r['formula'] for r in native.trial.read('results/feature-comparison/rows.json'))
    for pattern in ('*/freeze.json','*/packed-freeze.json'):
        for p in native.HERE.glob(pattern): history.update(json.loads(p.read_text()).get('formulas',[]))
    forms=[]
    for i,pattern in enumerate(PATTERNS):
        values=range(1,32) if i==2 else range(507,2048,8)
        chosen=[pattern.format(k) for k in values if pattern.format(k) not in history][:4]
        assert len(chosen)==4; forms.extend(chosen)
    native.trial.save('plan.json',dict(formulas=forms,fits=2,workers=1,target_syntheses=16,packing_jobs=16,scope='Fresh formulas in four related structural groups; fixed full/union maximum'))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','freeze','measure']);s=p.parse_args().stage
    if s=='prepare':prepare()
    elif s=='freeze':native.trial.save('packed-freeze.json',run(json.loads((native.trial.OUT/'plan.json').read_text())['formulas']))
    else:native.measure()
