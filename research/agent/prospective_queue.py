"""Freeze verification queues, then independently measure a small new RV32 panel."""
import argparse
import hashlib
import json
from pathlib import Path
from time import monotonic

import numpy as np
from verification_queue import predict, CAPS
from retrieve import ROOT
from isaforge.rtl import verify_rtl_batch
from isaforge.synthesis import run_synthesis

OUT = Path(__file__).resolve().parent/'queue-pilot'
WORK = ROOT/'generated/agent-queue-pilot'
TEMPLATES = [
    'xor(add(sra(xori(in0,{k}),andi(in1,7)),in1),andi(in0,{m}))',
    'add(xor(srli(in1,3),andi(in0,{m})),addi(in0,{k}))',
    'xor(add(slli(in0,2),xori(in1,{k})),srai(andi(in1,{m}),4))',
]
PARAMETERS = [(73,2039),(149,7903),(317,32509),(601,64507)]


def write(name, body):
    OUT.mkdir(exist_ok=True)
    with (OUT/name).open('x') as stream:
        json.dump(body,stream,indent=2,allow_nan=False)
        stream.write('\n')


def freeze():
    start = monotonic()
    rows = [dict(formula=t.format(k=k,m=m)) for t in TEMPLATES for k,m in PARAMETERS]
    history = set(json.loads((ROOT/'results/control-sharing-coverage-data/historical-formulas.json').read_text()))
    for folder in ('control-sharing-coverage-validation','control-sharing-coverage-data'):
        for filename in ('candidates.json','pool-candidates.json'):
            p=ROOT/'results'/folder/filename
            if p.exists():
                history.update(r['formula'] for r in json.loads(p.read_text()))
    formulas=[r['formula'] for r in rows]
    if len(set(formulas))!=12 or set(formulas)&history:
        raise ValueError('Exact formula overlap')
    model=predict.load('base')
    x,_=predict.runtime.FeatureExtractor(WORK/'features', frozen_tool=model.frozen_tool).matrix(rows,workers=1)
    points=model.predict_features(rows,x)
    base=np.array([r['predicted_lut4'] for r in points])
    trees=np.array([t.predict(x[:,predict.runtime.mapping_indices()]) for t in model.estimator.estimators_])
    trees[:,predict.runtime.v5.original_zero(x[:,:len(predict.runtime.v5.columns())])]=0
    accepts=base[:,None]<=CAPS
    votes=((trees[:,:,None]<=CAPS)!=accepts).mean(axis=0)
    score={'accept_votes':(votes*accepts).sum(axis=1),
           'accept_distance':-np.min(np.where(accepts,CAPS-base[:,None],np.inf),axis=1),
           'tree_votes':votes.sum(axis=1)}
    write('freeze.json',dict(formulas=formulas,predictions=base.tolist(),history_size=len(history),
                             caps=CAPS.tolist(),tool=model.frozen_tool,
                             queues={k:np.argsort(-v,kind='stable')[:2].tolist() for k,v in score.items()},
                             work_seconds=monotonic()-start))


def measure():
    start=monotonic()
    frozen=(OUT/'freeze.json').read_bytes()
    f=json.loads(frozen)
    proof=verify_rtl_batch(f['formulas'],WORK/'proof',random_vectors=256,seed=20261113,timeout=25)
    if not proof['verified']:
        raise ValueError('RTL verification failed')
    labels=[]
    for i,formula in enumerate(f['formulas']):
        tick=monotonic()
        result=run_synthesis(formula,WORK/'labels'/str(i),timeout=10)
        labels.append(dict(index=i,lut4=result['ice40_lut4_count'],rtl_sha256=result['rtl_sha256'],
                           seconds=monotonic()-tick))
    truth=np.array([row['lut4'] for row in labels])
    base=np.array(f['predictions'])
    fa=(base[:,None]<=CAPS)&(truth[:,None]>CAPS)
    fr=(base[:,None]>CAPS)&(truth[:,None]<=CAPS)
    write('outcome.json',dict(freeze_sha256=hashlib.sha256(frozen).hexdigest(),labels=labels,
          rtl_comparisons=proof['total_comparisons'],base_fa=fa.sum(axis=0).tolist(),base_fr=fr.sum(axis=0).tolist(),
          queues={k:dict(caught_fa=fa[ids].sum(axis=0).tolist(),caught_fr=fr[ids].sum(axis=0).tolist(),
                         label_seconds=sum(labels[i]['seconds'] for i in ids)) for k,ids in f['queues'].items()},
          measurement_seconds=monotonic()-start,base_mae=float(np.mean(abs(base-truth)))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    freeze() if parser.parse_args().stage=='freeze' else measure()
