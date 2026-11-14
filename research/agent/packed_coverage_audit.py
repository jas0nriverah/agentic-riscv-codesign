"""Audit structural training support without training or measuring new circuits."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from calibration_gate import ROOT, predict
HERE=Path(__file__).resolve().parent

def shape(node):
    if isinstance(node.value,int): return '#'
    return str(node.value)+('('+','.join(shape(c) for c in node.children)+')' if node.children else '')

def subtrees(node):
    yield shape(node)
    for c in node.children: yield from subtrees(c)

def run():
    original=json.loads((ROOT/'results/feature-comparison/rows.json').read_text())
    labels=json.loads((HERE/'full-packed/outcome.json').read_text())['training_labels']
    targeted=json.loads((HERE/'packed-baseline/outcome.json').read_text())['training']
    training=[dict(formula=r['formula'],label=y) for r,y in zip(original,labels)]
    training += [dict(formula=r['formula'],label=r['packed_logic_cells']) for r in targeted]
    assert len(training)==len({r['formula'] for r in training})==1937
    by_shape=defaultdict(list)
    for r in training:
        node=predict.parse_formula(r['formula'])
        r['shape']=shape(node); r['subtrees']=set(subtrees(node)); by_shape[r['shape']].append(r)
    results={}
    evidence=json.loads((HERE/'packed-features.json').read_text())
    for panel,data in evidence['panels'].items():
        groups=defaultdict(list)
        for f,y,p in zip(data['formulas'],data['labels'],data['predictions']['selected']):
            groups[shape(predict.parse_formula(f))].append(dict(formula=f,label=y,prediction=p))
        result=[]
        for signature,rows in groups.items():
            support=by_shape[signature]
            query=set(subtrees(predict.parse_formula(rows[0]['formula'])))
            ranked=sorted(training,key=lambda r:(-len(query&r['subtrees'])/len(query|r['subtrees']),r['formula']))[:3]
            result.append(dict(shape=signature,test_rows=rows,mae=sum(abs(r['label']-r['prediction']) for r in rows)/len(rows),same_shape_training_count=len(support),same_shape_label_range=[min(r['label'] for r in support),max(r['label'] for r in support)] if support else None,nearest_subtree_jaccard=[dict(formula=r['formula'],label=r['label'],similarity=len(query&r['subtrees'])/len(query|r['subtrees'])) for r in ranked]))
        results[panel]=sorted(result,key=lambda r:-r['mae'])
    return dict(scope='Descriptive consumed-panel coverage audit; literal-normalized trees, not semantic equivalence or calibrated OOD detection',training_rows=1937,panels=results,evidence_sha256=sha256((HERE/'packed-features.json').read_bytes()).hexdigest())

if __name__=='__main__':
    out=HERE/'packed-coverage-audit.json'
    with out.open('x') as f:json.dump(run(),f,indent=2);f.write('\n')
