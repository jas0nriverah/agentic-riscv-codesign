"""Structural-support inventory for actual static application candidates."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from calibration_gate import predict,ROOT
HERE=Path(__file__).resolve().parent

def shape(formula):
    def visit(node):
        if type(node.value) is int:return '#'
        return str(node.value)+('('+','.join(visit(c) for c in node.children)+')' if node.children else '')
    return visit(predict.parse_formula(formula))

def normalized_shape(formula):
    node=predict.parse_formula(formula)
    def render(node,swap):
        if type(node.value) is int:return '#'
        value=str(node.value)
        if swap and value in ('in0','in1'):value='in1' if value=='in0' else 'in0'
        children=[render(c,swap) for c in node.children]
        if value in ('add','mul','and','or','xor'):children.sort()
        return value+('('+','.join(children)+')' if children else '')
    return min(render(node,False),render(node,True))

def main():
    paths=['results/feature-comparison/rows.json','research/agent/packed-baseline/outcome.json','research/agent/comparator-coverage/training.json','research/agent/comparator-refinement/training.json','research/agent/application-operation-audit/outcome.json','research/agent/shift-expert-validation/consumed-replay.json']
    original=json.loads((ROOT/paths[0]).read_text())
    targeted=json.loads((ROOT/paths[1]).read_text())['training']
    base=[r['formula'] for r in original+targeted]
    refined=base+[r['formula'] for p in paths[2:4] for r in json.loads((ROOT/p).read_text())['training']]
    if len(base)!=1937 or len(set(base))!=1937 or len(refined)!=1969 or len(set(refined))!=1969:raise ValueError('Training population identity mismatch')
    support={'baseline1937':Counter(map(shape,base)),'refined1969':Counter(map(shape,refined))}
    normalized_support={'baseline1937':Counter(map(normalized_shape,base)),'refined1969':Counter(map(normalized_shape,refined))}
    applications=json.loads((ROOT/paths[4]).read_text())['applications']
    consumed=json.loads((ROOT/paths[5]).read_text())
    panels={};all_patterns={}
    for name,panel in applications.items():
        forms=[r['formula'] for r in panel['panels']['4']['formulas']]
        known={}
        if name in consumed:
            r=consumed[name]
            known={f:dict(measured=y,predicted=p,absolute_error=abs(y-p)) for f,y,p in zip(r['formulas'],r['labels'],r['predictions']['control'],strict=True)}
        rows=[]
        for f in forms:
            key=shape(f);counts={a:c[key] for a,c in support.items()}
            normal_counts={a:c[normalized_shape(f)] for a,c in normalized_support.items()}
            rows.append(dict(formula=f,shape=key,normalized_shape=normalized_shape(f),training_counts=counts,normalized_training_counts=normal_counts,consumed_measurement=known.get(f)))
            entry=all_patterns.setdefault(key,dict(applications=set(),formulas=set(),training_counts=counts,normalized_training_counts=normal_counts))
            entry['applications'].add(name);entry['formulas'].add(f)
        panels[name]=dict(pool_size=len(forms),unsupported_baseline=sum(r['training_counts']['baseline1937']==0 for r in rows),unsupported_refined=sum(r['training_counts']['refined1969']==0 for r in rows),unsupported_after_normalization=sum(r['normalized_training_counts']['baseline1937']==0 for r in rows),unsupported_refined_after_normalization=sum(r['normalized_training_counts']['refined1969']==0 for r in rows),consumed_measured=sum(r['consumed_measurement'] is not None for r in rows),rows=rows)
    opportunities=[]
    for key,v in all_patterns.items():
        if v['normalized_training_counts']['baseline1937']==0:
            opportunities.append(dict(shape=key,applications=sorted(v['applications']),formulas=sorted(v['formulas']),training_counts=v['training_counts'],normalized_training_counts=v['normalized_training_counts']))
    opportunities.sort(key=lambda x:(-len(x['applications']),-len(x['formulas']),x['shape']))
    result=dict(scope='Structural support only: integer constants masked, operators/input identity/order retained. Same shape does not imply similar hardware cost, semantic equivalence, adequate training or good accuracy. Existing applications and measurements are consumed.',normalization='Also report constant-masked structure after commutative child sorting and global in0/in1 renaming; no reassociation or hardware-cost equivalence claimed.',source_sha256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in paths},panels=panels,unsupported_shapes=opportunities,compute=dict(fits=0,new_labels=0),selection='Rank unsupported shapes by number of applications, then distinct formulas, then lexical shape; no predicted-gain selection')
    out=HERE/'application-training-coverage';out.mkdir(exist_ok=True)
    with (out/'normalized-outcome.json').open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps({k:{a:b for a,b in v.items() if a!='rows'} for k,v in panels.items()},indent=2))
    print('Top unsupported shapes:',json.dumps(opportunities[:5],indent=2))

if __name__=='__main__':main()
