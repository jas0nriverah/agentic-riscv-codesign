"""Retrieve measured template offsets by ordered, parameter-aware expression matching."""
import json
from statistics import mean
from calibration_gate import TEMPLATES, correct, predict, read
from predict_calibrated import PARAMETERS, settings
from retrieve import git

PILOT = '240ba19f'
BOOLEAN = {'or', 'xor', 'and'}
# A placeholder sits only at the declared calibration parameter position.
SOURCES = {key:predict.parse_formula(pattern.format(123456789)) for key,pattern in TEMPLATES.items()}


def distance(node, reference, allowed):
    a,b = node.value,reference.value
    if b == 123456789:
        return 0 if type(a) is int and a in allowed else float('inf')
    if len(node.children)!=len(reference.children):
        return float('inf')
    if a==b:
        cost=0
    elif a in BOOLEAN and b in BOOLEAN:
        cost=1
    elif a in ('in0','in1') and b in ('in0','in1'):
        cost=1
    else:
        return float('inf')
    return cost+sum(distance(x,y,allowed) for x,y in zip(node.children,reference.children))


def infer(formula, base):
    node=predict.parse_formula(formula)
    distances={name:distance(node,ref,PARAMETERS['multiply' if 'mul' in name else 'shift'])
               for name,ref in SOURCES.items()}
    best=min(distances.values())
    sources=[k for k,v in distances.items() if v==best and v<=2]
    estimates=[]
    for name in sources:
        shift,weight=settings()[name]
        estimates.append(base+weight*(correct(base,shift)-base))
    return sources,mean(estimates) if estimates else base


def summarize(rows):
    routed=[]
    for formula,b,y in rows:
        sources,p=infer(formula,b)
        assert all((p<=cap)==(b<=cap) for cap in (32,64,128))
        routed.append(dict(formula=formula,sources=sources,base=b,prediction=p,actual=y))
    return dict(rows=len(rows), matched=sum(bool(r['sources']) for r in routed),
                changed=sum(r['base']!=r['prediction'] for r in routed),
                metrics={k:dict(mae=mean(abs(r[k]-r['actual']) for r in routed),
                                worst_under=max(0,max(r['actual']-r[k] for r in routed))) for k in ('base','prediction')},
                matches=[r for r in routed if r['sources']])


def main():
    def pilot(name):
        return json.loads(git('show',f'{PILOT}:research/agent/operator-transfer-pilot/{name}.json'))
    frozen=pilot('freeze')
    result=summarize(zip_rows := list(zip(frozen['formulas'],frozen['base'],pilot('outcome')['labels'],strict=True)))
    manual=[sources for _,values,sources in frozen['trial_specs'] for _ in values]
    result['manual_source_sets_reproduced']=sum(set(infer(f,b)[0])==set(refs)
                                               for (f,b,_),refs in zip(zip_rows,manual,strict=True))
    panels={'operator_transfer':result}
    for panel in ('research-baselines','application-transfer'):
        observations=read(f'results/{panel}/observations.json')['rows']
        panels[panel]=summarize([(r['formula'],r['predictions']['base'],r['measured_lut4']) for r in observations])
    return panels


if __name__=='__main__':
    print(json.dumps(main(),indent=2,allow_nan=False))
