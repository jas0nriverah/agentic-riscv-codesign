"""Bounded regret-tree routing with immutable budget decisions and abstentions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import time
import joblib
import numpy as np
from sklearn.tree import DecisionTreeRegressor,export_text
from prelut_domain_router import infer_routed
from prelut_selective_inference import infer

HERE=Path(__file__).resolve().parent
OUT=HERE/'prelut-learned-router'
PANELS=['prelut-fresh-validation','prelut-composition-validation','prelut-router-validation','xxhash-coverage-expansion']
MODEL_PATHS={'reverse_subtraction':'prelut-fresh-validation/models.joblib','expanded_arithmetic':'xxhash-coverage-expansion/models.joblib'}

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')

def route(gate,models,formula,vector,cap=64):
    baseline=infer_routed(models,formula,vector,cap)
    if baseline['status']!='estimate_only':return dict(baseline,gate_reason='preserve_abstention')
    other='expanded_arithmetic' if baseline['expert']=='reverse_subtraction' else 'reverse_subtraction'
    alternate=infer(models[other],vector,cap)
    if alternate['status']!='estimate_only':return dict(baseline,gate_reason='alternate_abstains')
    a=baseline['predicted_cells'];b=alternate['predicted_cells']
    if any((a<=c)!=(b<=c) for c in {32,64,128,cap}):return dict(baseline,gate_reason='preserve_budget_decisions')
    # Positive target means expanded error exceeds specialist error.
    regret=float(gate.predict([vector])[0])
    selected='reverse_subtraction' if regret>0 else 'expanded_arithmetic'
    if regret==0:selected=baseline['expert']
    response=baseline if selected==baseline['expert'] else alternate
    return dict(response,expert=selected,gate_reason='learned_error_difference',predicted_regret=regret)

def score(responses,labels):
    idx=[i for i,r in enumerate(responses) if r['status']=='estimate_only']
    if not idx:return dict(predicted=0,abstained=len(labels),metrics={})
    p=np.array([responses[i]['predicted_cells'] for i in idx]);y=np.array([labels[i] for i in idx]);e=np.abs(p-y)
    m=dict(mae=float(e.mean()),worst_under=float(max(0,max(y-p))),worst_over=float(max(0,max(p-y))))
    for c in [32,64,128]:
        m[f'cap{c}_false_accept']=int(sum((p<=c)&(y>c)));m[f'cap{c}_false_reject']=int(sum((p>c)&(y<=c)))
    return dict(predicted=len(idx),abstained=len(labels)-len(idx),indices=idx,metrics=m)

def prepare():
    OUT.mkdir(exist_ok=True)
    paths=list(MODEL_PATHS.values())+['prelut_domain_router.py','prelut_selective_inference.py','prelut-development-corpus/outcome.json','xxhash-application/packed-freeze.json']
    paths += [f'{p}/{n}.json' for p in PANELS for n in ['packed-freeze','outcome']]
    save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        training_panels=PANELS[:2],evaluation_panels=PANELS[2:],fits=2,workers=1,new_labels=0,
        parameters=[dict(max_depth=d,min_samples_leaf=4,random_state=2026111403) for d in [1,2]],
        target='Absolute error of expanded expert minus absolute error of specialist. Train only rows supported by both frozen experts, excluded from their training sets.',
        selection='Depth2 primary, depth1 ablation. No winner selection from evaluation. Both evaluation panels already consumed; no independent validation claim.',
        rule='Keep structural-router abstentions. Switch only if both experts support row and agree on all three fixed caps and caller cap. No cap rounding.',
        gate='Every evaluated panel and template: MAE and both tails no worse; budget counts and coverage identical. No production promotion.',
        literature='https://proceedings.mlr.press/v119/mozannar20b.html; inspired by error-sensitive expert allocation, not a replication or application of its consistency guarantee.'))

def run():
    plan=json.loads((OUT/'plan.json').read_text())
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Implementation changed')
    models={k:joblib.load(HERE/v) for k,v in MODEL_PATHS.items()}
    data={p:(json.loads((HERE/p/'packed-freeze.json').read_text()),json.loads((HERE/p/'outcome.json').read_text())['packed_labels']) for p in PANELS}
    training=set(r['formula'] for r in json.loads((HERE/'prelut-development-corpus/outcome.json').read_text())['rows'])
    training.update(json.loads((HERE/'xxhash-application/packed-freeze.json').read_text())['formulas'])
    x=[];target=[];identities=[]
    for panel in plan['training_panels']:
        f,y=data[panel]
        if set(f['formulas'])&training:raise ValueError('Expert in-sample routing target')
        for i,(form,v,label) in enumerate(zip(f['formulas'],f['features'],y,strict=True)):
            a=infer(models['reverse_subtraction'],v,64);b=infer(models['expanded_arithmetic'],v,64)
            if a['status']==b['status']=='estimate_only':
                x.append(v);target.append(abs(b['predicted_cells']-label)-abs(a['predicted_cells']-label));identities.append(dict(panel=panel,index=i,formula=form))
    seen={r['formula'] for r in identities}
    for panel in plan['evaluation_panels']:
        if seen&set(data[panel][0]['formulas']):raise ValueError('Gate train/evaluation overlap')
    start=time.monotonic();results={}
    for params in plan['parameters']:
        name=f"depth{params['max_depth']}";gate=DecisionTreeRegressor(**params).fit(x,target)
        joblib.dump(gate,OUT/(name+'.joblib'),compress=3);saved=joblib.load(OUT/(name+'.joblib'))
        panels={}
        for panel,(f,y) in data.items():
            baseline=[infer_routed(models,form,v,64) for form,v in zip(f['formulas'],f['features'],strict=True)]
            candidate=[route(saved,models,form,v) for form,v in zip(f['formulas'],f['features'],strict=True)]
            if candidate!=[route(gate,models,form,v) for form,v in zip(f['formulas'],f['features'],strict=True)]:raise ValueError('Artifact replay mismatch')
            before=score(baseline,y);after=score(candidate,y)
            if before['indices']!=after['indices']:raise ValueError('Coverage changed')
            if any(before['metrics'][k]!=after['metrics'][k] for k in before['metrics'] if 'cap' in k):raise ValueError('Budget decisions changed')
            failures=[k for k,v in before['metrics'].items() if after['metrics'][k]>v+1e-12]
            groups={}
            if panel!='xxhash-coverage-expansion':
                for g in range(4):
                    b=score(baseline[g*4:g*4+4],y[g*4:g*4+4]);a=score(candidate[g*4:g*4+4],y[g*4:g*4+4]);groups[str(g)]=dict(reference=b,candidate=a)
                    failures.extend(f'template{g}:{k}' for k,v in b['metrics'].items() if a['metrics'][k]>v+1e-12)
            panels[panel]=dict(role='training' if panel in plan['training_panels'] else 'consumed_evaluation',reference=before,candidate=after,groups=groups,regressions=failures,responses=candidate)
        results[name]=dict(tree=export_text(gate,feature_names=['not','xor','and','or','mux','carry','lut','other']),sha256=sha256((OUT/(name+'.joblib')).read_bytes()).hexdigest(),panels=panels)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),fit_count=2,training_rows=identities,training_target=target,seconds=time.monotonic()-start,results=results,scope='Consumed development, no independent validation or promotion.'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();{'prepare':prepare,'run':run}[a.stage]()
