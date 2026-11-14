"""Matched-budget retrospective evaluation; measurement is not model training."""
from hashlib import sha256
import json
from pathlib import Path
from budget_priority import select,CAPS
HERE=Path(__file__).resolve().parent

def score(rows,selected):
    chosen=set(selected)
    if not chosen<=set(r['formula'] for r in rows):raise ValueError('Selection outside panel')
    captured=sum(abs(r['prediction']-r['measured']) for r in rows if r['formula'] in chosen)
    caps={}
    for cap in CAPS:
        fa=[r for r in rows if r['prediction']<=cap<r['measured']]
        fr=[r for r in rows if r['measured']<=cap<r['prediction']]
        caps[cap]=dict(total_false_accept=len(fa),caught_false_accept=sum(r['formula'] in chosen for r in fa),remaining_false_accept=sum(r['formula'] not in chosen for r in fa),total_false_reject=len(fr),caught_false_reject=sum(r['formula'] in chosen for r in fr),remaining_false_reject=sum(r['formula'] not in chosen for r in fr))
    return dict(selected_formulas=selected,captured_absolute_error=captured,budget_errors=caps)

def main():
    source=HERE/'coverage-error-diagnostic/outcome.json';raw=source.read_bytes();prior=json.loads(raw);panels={}
    for name,p in prior['panels'].items():
        rows=p['rows'];k=4
        priority=select([dict(formula=r['formula'],prediction=r['prediction']) for r in rows],k)
        a=score(rows,[r['formula'] for r in priority]);b=score(rows,p['diagnostic']['selected_formulas'])
        uniform=dict(expected_error_capture=p['diagnostic']['expected_uniform_random_capture'],expected_caught_errors={c:dict(false_accept=v['total_false_accept']*k/len(rows),false_reject=v['total_false_reject']*k/len(rows)) for c,v in a['budget_errors'].items()})
        panels[name]=dict(count=len(rows),measurements=k,boundary=a,support=b,uniform=uniform,priority=priority)
    result=dict(source_sha256=sha256(raw).hexdigest(),policy_sha256=sha256((HERE/'budget_priority.py').read_bytes()).hexdigest(),scope='Consumed application replay; no independent validation or actual measurement scheduling. Existing error capture is not expected training improvement. Unselected errors remain; nearest-boundary priority is not a calibrated risk score.',panels=panels,fits=0,new_measurements=0)
    out=HERE/'budget-priority-diagnostic';out.mkdir(exist_ok=True)
    with (out/'outcome.json').open('x') as f:json.dump(result,f,indent=2)
    for name,p in panels.items():print(name,json.dumps(p,indent=2))

if __name__=='__main__':main()
