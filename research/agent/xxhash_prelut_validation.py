"""Measure the unchanged, hash-selected xxHash application sample."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import heatshrink_baseline as trial

HERE=Path(__file__).resolve().parent
trial.OUT=HERE/'xxhash-application';trial.WORK=trial.ROOT/'generated/xxhash-validation'

def freeze():
    inventory=trial.read('inventory.json');coverage=trial.read('coverage.json')
    if sha256((trial.OUT/'inventory.json').read_bytes()).hexdigest()!=coverage['inventory_sha256']:raise ValueError('Inventory changed')
    by_formula={r['formula']:r for r in coverage['rows']};sample=inventory['sample']
    if len(sample)!=16 or len(set(sample))!=16:raise ValueError('Sample changed')
    rows=[by_formula[f] for f in sample]
    if not all(r['outside_training_range'] and len(set(r['predictions'].values()))==1 for r in rows):raise ValueError('Expected identical fallback arms')
    plan=dict(test=sample,inventory_sha256=coverage['inventory_sha256'],fits=0,new_labels=16,workers=1,
              scope='Application sample fixed before predictions. Every arm is identical fallback; pooled metrics only, no arbitrary four-row subgroups. All selected circuits retained.')
    trial.save('plan.json',plan)
    predictions={a:[r['predictions'][a] for r in rows] for a in ['forest','supported_positive','supported_residual']}
    predictions['control']=predictions['forest']
    trial.save('packed-freeze.json',dict(formulas=sample,predictions=predictions,source_sha256={name:sha256((trial.OUT/name).read_bytes()).hexdigest() for name in ['plan.json','inventory.json','coverage.json','feature-evidence.zip']}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['freeze','measure']);a=p.parse_args();{'freeze':freeze,'measure':trial.measure}[a.stage]()
