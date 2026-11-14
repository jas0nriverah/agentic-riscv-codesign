"""Label-free nearest-training-cohort gate; consumed evaluation only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from lut_semantics import semantic_counts
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent;OUT=HERE/'coverage-distance-router'

def choose(old,new,query,scale):
    old=np.asarray(old,float);new=np.asarray(new,float);q=np.asarray(query,float);scale=np.asarray(scale,float)
    if old.ndim!=2 or new.ndim!=2 or old.shape[1:]!=q.shape or new.shape[1:]!=q.shape or scale.shape!=q.shape or not len(old) or not len(new):raise ValueError('Invalid cohorts')
    if not all(np.isfinite(x).all() for x in (old,new,q,scale)) or np.any(scale<=0):raise ValueError('Invalid inputs')
    a=float(np.min(np.linalg.norm((old-q)/scale,axis=1)));b=float(np.min(np.linalg.norm((new-q)/scale,axis=1)))
    return dict(use_expanded=b<a,old_distance=a,new_distance=b)
def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')
def prepare():
    paths=['residual-resolution/outcome.json','mapped-training-targets/outcome.json','power-constant-coverage/feature-evidence.zip','power-coverage-model/outcome.json','extreme-add-model/outcome.json','lut_semantics.py','prelut_learned_router.py']
    old=json.loads((HERE/'power-coverage-model/outcome.json').read_text());paths.extend(f'{p}/outcome.json' for p in old['results'])
    OUT.mkdir(exist_ok=True);save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),rule='Original112 training population standard deviations, zero scale replaced1. Use expanded response iff nearest new16 distance strictly below nearest original112 distance; ties original. Preserve unsupported responses. No labels enter gate, no thresholds fitted.',scope='Post-hoc development routing hypothesis; no independent transfer or promotion.',fits=0,new_labels=0))
def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    old=np.asarray([r['features'] for r in json.loads((HERE/'mapped-training-targets/outcome.json').read_text())['rows']]);scale=old.std(0);scale[scale==0]=1
    with ZipFile(HERE/'power-constant-coverage/feature-evidence.zip') as z:new=[semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate']) for i in range(16)]
    prior=json.loads((HERE/'power-coverage-model/outcome.json').read_text());vectors=json.loads((HERE/'extreme-add-model/outcome.json').read_text());results={};failures=[]
    for panel,r in prior['results'].items():
        ys=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];ref=r['responses']['reference'];expanded=r['responses']['candidate'];decisions=[choose(old,new,v,scale) for v in vectors['results'][panel]['semantic_features']];seq=[b if d['use_expanded'] and a['status']=='estimate_only' else a for a,b,d in zip(ref,expanded,decisions,strict=True)];groups={};bad=[]
        for name,g in r['comparisons'].items():
            idx=g['reference'].get('indices',[])
            # Stored group indices are local: recover global membership from original review.
            original=json.loads((HERE/'residual-resolution/outcome.json').read_text())['results'][panel]['comparisons'][name]['indices'];idx=original
            m={a:score([s[i] for i in idx],[ys[i] for i in idx]) for a,s in [('reference',ref),('candidate',seq)]};groups[name]=m;bad.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        results[panel]=dict(responses=seq,decisions=decisions,groups=groups,regressions=bad);failures.extend(f'{panel}:{b}' for b in bad);print(panel,score(ref,ys)['metrics']['mae'],score(seq,ys)['metrics']['mae'],sum(d['use_expanded'] for d in decisions),bad)
    save('outcome.json',dict(scale=scale.tolist(),results=results,regressions=failures,passed_gate=not failures,production_promotion=False,plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest()))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
