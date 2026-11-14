"""Training-fold sign-consistency filter for a frozen structural gate."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import joblib
import numpy as np
from addition_bit_features import features
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent;OUT=HERE/'stable-coverage-gate'

def stable(stats):
    return set(stats)=={0,1,2} and all(len(v)>=2 and float(np.mean(v))>0 for v in stats.values())
def save(n,v):
    with (OUT/n).open('x') as f:json.dump(v,f,indent=2);f.write('\n')
def prepare():
    paths=['coverage-crossfit/outcome.json','structural-coverage-gate/gate.joblib','structural-coverage-gate/outcome.json','power-coverage-model/outcome.json','extreme-add-model/outcome.json','residual-resolution/outcome.json','addition_bit_features.py','prelut_learned_router.py']
    panels=json.loads((HERE/'power-coverage-model/outcome.json').read_text())['results'];paths.extend(f'{p}/{n}.json' for p in panels for n in ('outcome','packed-freeze'))
    OUT.mkdir(exist_ok=True);save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),rule='Use frozen structural gate only in leaves with at least2 eligible training crossfit rows from each of3 folds and strictly positive mean gain in each fold. Otherwise original. No fitted thresholds or new gate fit.',scope='Training-fold consistency heuristic, not independent calibration or statistical confidence bound.',fits=0,new_labels=0))
def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    gate=joblib.load(HERE/'structural-coverage-gate/gate.joblib');cross=json.loads((HERE/'coverage-crossfit/outcome.json').read_text())['rows'];priorgate=json.loads((HERE/'structural-coverage-gate/outcome.json').read_text());rows=[cross[i] for i in priorgate['training_indices']];leaves=gate.apply([r['features']+features(r['formula']) for r in rows]);stats={}
    for leaf,r in zip(leaves,rows,strict=True):stats.setdefault(int(leaf),{}).setdefault(r['fold'],[]).append(r['absolute_error_gain'])
    allowed={leaf for leaf,s in stats.items() if stable(s)};summary={leaf:dict(allowed=leaf in allowed,folds={f:dict(count=len(v),mean_gain=float(np.mean(v))) for f,v in s.items()}) for leaf,s in stats.items()};print('leaf stability',summary)
    original=json.loads((HERE/'power-coverage-model/outcome.json').read_text());vectors=json.loads((HERE/'extreme-add-model/outcome.json').read_text());definitions=json.loads((HERE/'residual-resolution/outcome.json').read_text());results={};failures=[]
    for panel,r in original['results'].items():
        forms=json.loads((HERE/panel/'packed-freeze.json').read_text())['formulas'];ys=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];vs=[v+features(f) for v,f in zip(vectors['results'][panel]['semantic_features'],forms,strict=True)];leaf=gate.apply(vs).tolist();selected=[yes and l in allowed for yes,l in zip(priorgate['results'][panel]['selected_expanded'],leaf,strict=True)];ref=r['responses']['reference'];seq=[b if yes else a for a,b,yes in zip(ref,r['responses']['candidate'],selected,strict=True)];groups={};bad=[]
        for name,g in definitions['results'][panel]['comparisons'].items():
            idx=g['indices'];m={a:score([s[i] for i in idx],[ys[i] for i in idx]) for a,s in [('reference',ref),('candidate',seq)]};groups[name]=m;bad.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        results[panel]=dict(responses=seq,selected_expanded=selected,leaves=leaf,groups=groups,regressions=bad);failures.extend(f'{panel}:{v}' for v in bad);print(panel,score(ref,ys)['metrics']['mae'],score(seq,ys)['metrics']['mae'],sum(selected),bad)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),leaf_stability=summary,results=results,regressions=failures,passed_gate=not failures,production_promotion=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
