"""Symmetric rounding and exhaustive integer-cap audit on consumed predictions."""
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
from prelut_integer_policy import integer_predictions
from prelut_learned_router import score

HERE=Path(__file__).resolve().parent;OUT=HERE/'residual-integer-audit'
CAPS=range(1,2049)

def intervals(prediction,label):
    if not math.isfinite(prediction) or prediction<0 or type(label) is not int or label<0:raise ValueError('Invalid prediction or target')
    def span(lo,hi):return [lo,hi] if lo<=hi else None
    return dict(false_accept=span(max(1,math.ceil(prediction)),min(2048,label-1)),false_reject=span(max(1,label),min(2048,math.ceil(prediction)-1)))

def counts(seq,labels):
    grid={k:[0]*2048 for k in ['false_accept','false_reject']};rows=[]
    for i,(r,y) in enumerate(zip(seq,labels,strict=True)):
        if r['status']!='estimate_only':continue
        spans=intervals(r['predicted_cells'],y);rows.append(dict(index=i,**spans))
        for k,v in spans.items():
            if v:
                for cap in range(v[0],v[1]+1):grid[k][cap-1]+=1
    return grid,rows

def ranges(values):
    result=[]
    for value in values:
        if result and value==result[-1][1]+1:result[-1][1]=value
        else:result.append([value,value])
    return result

def run():
    source=HERE/'residual-resolution/outcome.json';old=json.loads(source.read_text());results={};sources={str(source.relative_to(HERE)):sha256(source.read_bytes()).hexdigest()}
    for panel,r in old['results'].items():
        path=HERE/panel/'outcome.json';labels=json.loads(path.read_text())['packed_labels'];sources[str(path.relative_to(HERE))]=sha256(path.read_bytes()).hexdigest()
        rounded=deepcopy(r['responses'])
        for seq in rounded.values():
            for row in seq:
                if row['status']=='estimate_only':
                    row['predicted_cells']=float(integer_predictions([row['predicted_cells']])[0]);row['estimated_within_budget']=row['predicted_cells']<=row['cap']
        arms={};grids={};groups={};failures={}
        for name,seq in rounded.items():
            raw_grid,raw_rows=counts(r['responses'][name],labels);grid,round_rows=counts(seq,labels);grids[name]=grid
            arms[name]=dict(metrics=score(seq,labels),raw_cap_error_pairs={k:sum(v) for k,v in raw_grid.items()},rounded_cap_error_pairs={k:sum(v) for k,v in grid.items()},raw_intervals=raw_rows,rounded_intervals=round_rows,
                caps_worse_after_rounding={k:ranges([c for c in CAPS if grid[k][c-1]>raw_grid[k][c-1]]) for k in grid})
        for group,g in r['comparisons'].items():
            idx=g['indices'];groups[group]={name:score([seq[i] for i in idx],[labels[i] for i in idx]) for name,seq in rounded.items()}
        for ref in ['reference','semantic_reference','coverage_reference']:
            failed=[f'{g}:{k}' for g,m in groups.items() for k,v in m[ref]['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12]
            failures[ref]=dict(standard_endpoints=failed,all_cap_regressions={k:ranges([c for c in CAPS if grids['candidate'][k][c-1]>grids[ref][k][c-1]]) for k in grids[ref]})
        results[panel]=dict(arms=arms,groups=groups,regressions=failures)
    OUT.mkdir(exist_ok=True)
    save=dict(scope='Post-hoc uniform nearest-integer ties-to-even replay on consumed panels; original predictions unchanged. Caps1..2048 are a sensitivity grid, not a distribution of deployed budgets.',fits=0,new_labels=0,source_sha256=sources,implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),results=results)
    with (OUT/'outcome.json').open('x') as f:json.dump(save,f,indent=2);f.write('\n')
    for p,r in results.items():
        print(p,{a:v['metrics']['metrics']['mae'] for a,v in r['arms'].items()})
        print('candidate rounding effects',r['arms']['candidate']['caps_worse_after_rounding'])
        print('regressions',r['regressions'])

if __name__=='__main__':run()
