"""Scoped shift-linear specialist; low-shift extrapolation remains experimental."""
import argparse
from fractions import Fraction
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from calibration_gate import predict
from chained_add_router import covered
from commuted_add_router import commuted_covered
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent;OUT=HERE/'power-exact-specialist'

def exact_fit(shifts,labels):
    if len(shifts)!=len(labels) or len(shifts)<2 or any(type(v) is not int for v in shifts+labels):raise ValueError('Integer paired training data required')
    points=sorted(set(zip(shifts,labels)))
    a=points[0];b=next((p for p in points if p[0]!=a[0]),None)
    if b is None:raise ValueError('Two distinct shifts required')
    slope=Fraction(b[1]-a[1],b[0]-a[0]);intercept=Fraction(a[1])-slope*a[0]
    if any(intercept+slope*x!=y for x,y in points):raise ValueError('Training labels are not exactly affine')
    if slope.denominator!=1 or intercept.denominator!=1:raise ValueError('Integer coefficients required for this specialist')
    return int(intercept),int(slope)

def descriptor(formula):
    if not (covered(formula) or commuted_covered(formula)):return None
    n=predict.parse_formula(formula);immediate,operand=(n.children[1],n.children[0]) if covered(formula) else n.children
    return immediate.children[1].value,operand.children[1].value if operand.value=='slli' else 0

def estimate(model,formula):
    d=descriptor(formula)
    if d is None or d[0] not in model['constants'] or not 0<=d[1]<=model['max_shift']:return None
    return dict(prediction=max(0,model['intercept']+model['slope']*d[1]),extrapolation=d[1]<model['min_shift'])
def save(n,v):
    with (OUT/n).open('x') as f:json.dump(v,f,indent=2);f.write('\n')
def prepare():
    paths=['power-constant-coverage/packed-freeze.json','power-constant-coverage/outcome.json','power-constant-coverage/audit.json','residual-resolution/outcome.json','chained_add_router.py','commuted_add_router.py','prelut_learned_router.py']
    old=json.loads((HERE/'residual-resolution/outcome.json').read_text());paths.extend(f'{p}/{n}.json' for p in old['results'] for n in ('outcome','packed-freeze'))
    OUT.mkdir(exist_ok=True);save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),fits=1,new_labels=0,rule='Derive rational intercept+slope*shift from two distinct training shifts and verify all16 labels exactly; require integer coefficients. Fail closed on any mismatch. Only exact addition domain and signed constants observed in that corpus, shift0 through maximum measured shift. Explicitly flag shifts below minimum measured shift as extrapolation. Preserve unsupported baseline cases and all other formulas. No rounding or boundary-specific coefficients.',scope='Post-hoc scoped model hypothesis; consumed comparison. Training fit alone does not validate low-shift extrapolation or a universal synthesis law.'))
def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    forms=json.loads((HERE/'power-constant-coverage/packed-freeze.json').read_text())['formulas'];ys=json.loads((HERE/'power-constant-coverage/outcome.json').read_text())['packed_labels'];d=[descriptor(f) for f in forms];shifts=[v[1] for v in d];design=np.column_stack([np.ones(len(shifts)),shifts]);coef=exact_fit(shifts,ys)
    model=dict(constants=sorted({v[0] for v in d}),min_shift=min(shifts),max_shift=max(shifts),intercept=coef[0],slope=coef[1]);save('model.json',model)
    old=json.loads((HERE/'residual-resolution/outcome.json').read_text());results={};failures=[]
    for panel,r in old['results'].items():
        f=json.loads((HERE/panel/'packed-freeze.json').read_text())['formulas'];y=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels']
        if set(f)&set(forms):raise ValueError('Training overlap')
        ref=r['responses']['candidate'];seq=deepcopy(ref);selected=[]
        for i,(row,formula) in enumerate(zip(seq,f,strict=True)):
            e=estimate(model,formula)
            if row['status']=='estimate_only' and e is not None:
                row.update(predicted_cells=e['prediction'],estimated_within_budget=e['prediction']<=row['cap'],expert='power_linear');selected.append(dict(index=i,**e))
        groups={};bad=[]
        for name,g in r['comparisons'].items():
            idx=g['indices'];m={a:score([s[i] for i in idx],[y[i] for i in idx]) for a,s in [('reference',ref),('candidate',seq)]};groups[name]=m;bad.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        results[panel]=dict(responses=seq,selected=selected,groups=groups,regressions=bad);failures.extend(f'{panel}:{v}' for v in bad);print(panel,score(ref,y)['metrics']['mae'],score(seq,y)['metrics']['mae'],selected,bad)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'model.json').read_bytes()).hexdigest(),training_max_error=float(np.max(np.abs(design@coef-ys))),results=results,regressions=failures,passed_gate=not failures,production_promotion=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
