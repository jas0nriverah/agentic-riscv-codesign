"""Post-hoc scope restriction; applicability is computed from the input AST only."""
import json
from pathlib import Path
from calibration_gate import predict
from review_packed import scores
HERE=Path(__file__).resolve().parent

def uses_subtraction(formula):
    def visit(node):return node.value=='sub' or any(visit(c) for c in node.children)
    return visit(predict.parse_formula(formula))

def route(forms,control,coverage):
    if not len(forms)==len(control)==len(coverage):raise ValueError('Length mismatch')
    return [b if uses_subtraction(f) else a for f,a,b in zip(forms,control,coverage)]

def retrospective():
    panels=json.loads((HERE/'arithmetic-packed/consumed-replay.json').read_text())
    for name in ('arithmetic-packed','arithmetic-transfer'):
        f=json.loads((HERE/name/'packed-freeze.json').read_text());o=json.loads((HERE/name/'outcome.json').read_text())
        panels[name]=dict(formulas=f['formulas'],labels=o['packed_labels'],predictions=f['predictions'])
    result={}
    for name,p in panels.items():
        values=route(p['formulas'],p['predictions']['control'],p['predictions']['coverage'])
        # QOI has 51 rows, so report its aggregate/budget endpoints separately.
        if len(values)==16:
            metrics={a:scores(v,p['labels']) for a,v in dict(**p['predictions'],routed=values).items()}
        else:
            metrics={}
            for a,v in dict(**p['predictions'],routed=values).items():
                y=p['labels'];metrics[a]=dict(mae=sum(abs(x-t) for x,t in zip(v,y))/len(y),worst_under=max(0,max(t-x for x,t in zip(v,y))),worst_over=max(0,max(x-t for x,t in zip(v,y))))
                for c in (32,64,128):
                    metrics[a][f'cap{c}_false_accept']=sum(x<=c<t for x,t in zip(v,y))
                    metrics[a][f'cap{c}_false_reject']=sum(t<=c<x for x,t in zip(v,y))
        result[name]=dict(routed_count=sum(uses_subtraction(f) for f in p['formulas']),metrics=metrics,routed_predictions=values)
    return dict(scope='Post-hoc routing on consumed panels, no new fits or independent validation',rule='Coverage only if formula AST contains sub; control otherwise',panels=result)

if __name__=='__main__':
    with (HERE/'subtraction-routing.json').open('x') as f:json.dump(retrospective(),f,indent=2);f.write('\n')
