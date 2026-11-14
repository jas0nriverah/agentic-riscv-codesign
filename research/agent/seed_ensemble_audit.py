"""Uniform averaging of three predeclared count forests; consumed-data replay."""
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent

def average(sequences):
    if not sequences or len({len(s) for s in sequences})!=1:raise ValueError('Unequal ensemble lengths')
    result=deepcopy(sequences[0])
    for i,row in enumerate(result):
        members=[s[i] for s in sequences]
        if len({r['status'] for r in members})!=1 or len({r['cap'] for r in members})!=1:raise ValueError('Inconsistent support or cap')
        if row['status']=='requires_measurement':
            if any(r['predicted_cells'] is not None for r in members):raise ValueError('Unsupported estimate')
            continue
        if row['status']!='estimate_only':raise ValueError('Unknown status')
        values=[r['predicted_cells'] for r in members]
        if any(v is None or not math.isfinite(v) or v<0 for v in values):raise ValueError('Invalid estimate')
        p=math.fsum(values)/len(values)
        row.update(predicted_cells=p,estimated_within_budget=p<=row['cap'])
    return result

def run():
    paths=['paired-feature-seeds/outcome.json','paired-feature-seeds/plan.json','residual-resolution/outcome.json'];sources={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths}
    multi=json.loads((HERE/paths[0]).read_text());plan=json.loads((HERE/paths[1]).read_text());old=json.loads((HERE/paths[2]).read_text());results={};failures=[]
    for panel,r in old['results'].items():
        p=HERE/panel/'outcome.json';ys=json.loads(p.read_text())['packed_labels'];sources[str(p.relative_to(HERE))]=sha256(p.read_bytes()).hexdigest()
        sequences=[multi['results'][str(seed)]['counts'][panel]['responses'] for seed in plan['seeds']]
        candidate=average(sequences);reference=r['responses']['candidate'];groups={};bad=[]
        for name,g in r['comparisons'].items():
            idx=g['indices'];m={arm:score([seq[i] for i in idx],[ys[i] for i in idx]) for arm,seq in [('reference',reference),('candidate',candidate)]}
            groups[name]=m;bad.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        results[panel]=dict(responses=candidate,groups=groups,regressions=bad);failures.extend(f'{panel}:{v}' for v in bad)
        print(panel,score(reference,ys)['metrics']['mae'],score(candidate,ys)['metrics']['mae'],bad)
    out=HERE/'seed-ensemble-audit';out.mkdir(exist_ok=True)
    with (out/'outcome.json').open('x') as f:
        json.dump(dict(scope='Post-hoc uniform averaging of three fixed count models on consumed panels; no new fits, labels, weight search or promotion.',source_sha256=sources,implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),seeds=plan['seeds'],results=results,regressions=failures,passed_gate=not failures,production_promotion=False),f,indent=2);f.write('\n')
if __name__=='__main__':run()
