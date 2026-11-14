"""Exploratory interpretable area expert using the constant carry-chain prefix."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from calibration_gate import predict
HERE=Path(__file__).resolve().parent

def features(formula):
    node=predict.parse_formula(formula);group=None
    if node.value=='xor' and node.children[1].value=='in1' and not node.children[1].children:
        node=node.children[0];group=2
    if node.value!='sub' or len(node.children)!=2:return None
    constant,data=node.children
    if constant.value!='addi' or constant.children[0].value!=0 or type(constant.children[1].value) is not int:return None
    if data.value=='in0' and not data.children:group=0 if group is None else group
    elif group is None and data.value in ('slli','srli') and data.children[0].value=='in0' and not data.children[0].children:
        if data.value=='slli' and data.children[1].value==1:group=1
        elif data.value=='srli' and data.children[1].value==3:group=3
        else:return None
    else:return None
    value=constant.children[1].value&0xffffffff
    ones=0
    while ones<32 and ((value>>ones)&1):ones+=1
    if ones==32:return None
    row=[float(group==i) for i in range(4)]+[float(ones)]
    return row

def fit(rows):
    eligible=[(features(r['formula']),r['packed_logic_cells']) for r in rows]
    eligible=[(x,y) for x,y in eligible if x is not None]
    x=np.asarray([x for x,y in eligible]);y=np.asarray([y for x,y in eligible])
    coef,_,rank,_=np.linalg.lstsq(x,y,rcond=None)
    if rank!=5:raise ValueError('Unidentified bit model')
    return dict(coefficients=coef.tolist(),training_count=len(y),rank=int(rank),training_mae=float(np.mean(abs(x@coef-y))),columns=['direct','left_shift1','xor_input','right_shift3','constant_trailing_ones'],scope='Only four prescribed structures and non-all-ones32-bit constants. Predictions rounded to integer packed cells; not calibrated feasibility.')

def predict_one(formula,model,fallback):
    x=features(formula)
    return fallback if x is None else float(max(0,np.rint(np.dot(x,model['coefficients']))))

def main():
    source=HERE/'reverse-sub-coverage';trainraw=(source/'training.json').read_bytes();model=fit(json.loads(trainraw)['training'])
    f=json.loads((source/'packed-freeze.json').read_text());o=json.loads((source/'outcome.json').read_text())
    predictions=[predict_one(form,model,p) for form,p in zip(f['formulas'],f['predictions']['coverage'])]
    from comparator_router_replay import metrics
    replay=dict(control=metrics(f['predictions']['coverage'],o['packed_labels'],True),bit_model=metrics(predictions,o['packed_labels'],True))
    out=HERE/'reverse-sub-bit-model';out.mkdir(exist_ok=True)
    artifact=dict(**model,training_sha256=sha256(trainraw).hexdigest(),implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    with (out/'model.json').open('x') as stream:json.dump(artifact,stream,indent=2)
    with (out/'replay.json').open('x') as stream:json.dump(dict(scope='Post-hoc feature hypothesis evaluated on consumed validation. No independent gain or promotion claim. All-ones exception retains coverage prediction.',predictions=predictions,eligible=sum(features(form) is not None for form in f['formulas']),metrics=replay),stream,indent=2)
    print(json.dumps(dict(model=artifact,replay=replay),indent=2))
if __name__=='__main__':main()
