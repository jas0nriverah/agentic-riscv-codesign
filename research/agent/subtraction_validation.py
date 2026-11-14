"""Freeze the subtraction-only router before new related composition measurements."""
import argparse
from hashlib import sha256
import json
import arithmetic_transfer as transfer
from subtraction_router import route
trial=transfer.trial
trial.OUT=trial.HERE/'subtraction-validation';trial.WORK=trial.ROOT/'generated/subtraction-validation'
trial.native.trial.OUT=trial.OUT;trial.native.trial.WORK=trial.WORK

def prepare():
    transfer.prepare()
    trial.save('routing-plan.json',dict(rule='Coverage model iff AST contains sub; unchanged control elsewhere',fits=2,workers=1,target_measurements=16,scope='Fresh parameters in changed compositions; no independent application claim',failure='Any fresh subgroup MAE or budget false-accept/reject count worse than control',router_sha256=sha256((trial.HERE/'subtraction_router.py').read_bytes()).hexdigest()))

def freeze():
    transfer.freeze()
    src=trial.OUT/'packed-freeze.json'; src.rename(trial.OUT/'component-freeze.json')
    f=json.loads((trial.OUT/'component-freeze.json').read_text())
    f['predictions']['routed']=route(f['formulas'],f['predictions']['control'],f['predictions']['coverage'])
    f['router_sha256']=sha256((trial.HERE/'subtraction_router.py').read_bytes()).hexdigest()
    trial.save('packed-freeze.json',f)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','freeze','test']);s=p.parse_args().stage
    {'prepare':prepare,'freeze':freeze,'test':trial.native.measure}[s]()
