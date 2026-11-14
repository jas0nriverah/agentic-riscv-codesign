"""Label-assisted diagnostic ceilings, never deployable prediction policies."""
from hashlib import sha256
import json
import joblib
from prelut_learned_router import HERE,PANELS,MODEL_PATHS,score
from prelut_domain_router import infer_routed
from prelut_selective_inference import infer

OUT=HERE/'prelut-routing-headroom'

def best(reference,alternate,label,preserve_budgets):
    if reference['status']!='estimate_only' or alternate['status']!='estimate_only':return reference
    a=reference['predicted_cells'];b=alternate['predicted_cells']
    if preserve_budgets and any((a<=c)!=(b<=c) for c in [32,64,128]):return reference
    return alternate if abs(b-label)<abs(a-label) else reference

def run():
    models={k:joblib.load(HERE/v) for k,v in MODEL_PATHS.items()}
    paths=list(MODEL_PATHS.values())+['prelut_learned_router.py','prelut_domain_router.py','prelut_selective_inference.py']
    results={}
    for panel in PANELS:
        paths.extend([f'{panel}/packed-freeze.json',f'{panel}/outcome.json'])
        f=json.loads((HERE/panel/'packed-freeze.json').read_text());y=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels']
        if not len(f['formulas'])==len(f['features'])==len(y):raise ValueError('Row mismatch')
        responses={k:[] for k in ['reference','budget_preserving_oracle','supported_oracle']};rows=[]
        for i,(form,v,label) in enumerate(zip(f['formulas'],f['features'],y,strict=True)):
            ref=infer_routed(models,form,v,64)
            key='expanded_arithmetic' if ref['expert']=='reverse_subtraction' else 'reverse_subtraction'
            alt=infer(models[key],v,64);alt=dict(alt,expert=key)
            responses['reference'].append(ref)
            responses['budget_preserving_oracle'].append(best(ref,alt,label,True))
            responses['supported_oracle'].append(best(ref,alt,label,False))
            rows.append(dict(index=i,formula=form,label=label,reference=ref,alternate=alt,
                             absolute_error=None if ref['predicted_cells'] is None else abs(ref['predicted_cells']-label)))
        metrics={k:score(v,y) for k,v in responses.items()}
        base=metrics['reference'];oracle=metrics['budget_preserving_oracle']
        if any(v['indices']!=base['indices'] for v in metrics.values()):raise ValueError('Oracle coverage mismatch')
        if any(base['metrics'][k]!=oracle['metrics'][k] for k in base['metrics'] if 'cap' in k):raise ValueError('Budget invariant failed')
        total=sum(r['absolute_error'] for r in rows if r['absolute_error'] is not None)
        fixed=sum(r['absolute_error'] for r in rows if r['absolute_error'] is not None and r['alternate']['status']!='estimate_only')
        results[panel]=dict(metrics=metrics,total_absolute_error=total,error_without_supported_alternate=fixed,
            fraction_error_without_supported_alternate=fixed/total if total else None,
            top_errors=sorted([r for r in rows if r['absolute_error'] is not None],key=lambda r:-r['absolute_error'])[:4],rows=rows)
    result=dict(scope='Post-hoc use of known labels to bound routing headroom for two frozen experts. Oracle is not deployable, independent validation or a learned model.',
        fits=0,new_labels=0,source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},
        implementation_sha256=sha256(__import__('pathlib').Path(__file__).read_bytes()).hexdigest(),results=results)
    OUT.mkdir(exist_ok=True)
    with (OUT/'outcome.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    for name,r in results.items():
        print(name,{k:v['metrics']['mae'] for k,v in r['metrics'].items()},'no_alternate_error_fraction',r['fraction_error_without_supported_alternate'])
        print([(v['formula'],v['label'],v['reference']['predicted_cells']) for v in r['top_errors']])

if __name__=='__main__':run()
