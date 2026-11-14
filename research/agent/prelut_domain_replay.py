"""Consumed selective replay with preservation checks, not fresh router validation."""
from hashlib import sha256
import json
from pathlib import Path
import joblib
from prelut_domain_router import infer_routed
from prelut_selective_inference import infer

HERE=Path(__file__).resolve().parent

def replay():
    paths=dict(reverse_subtraction=HERE/'prelut-fresh-validation/models.joblib',expanded_arithmetic=HERE/'xxhash-coverage-expansion/models.joblib')
    models={k:joblib.load(v) for k,v in paths.items()};panels={}
    for name in ['prelut-fresh-validation','prelut-composition-validation','xxhash-coverage-expansion']:
        folder=HERE/name;f=json.loads((folder/'packed-freeze.json').read_text());y=json.loads((folder/'outcome.json').read_text())['packed_labels']
        responses=[infer_routed(models,form,x,64) for form,x in zip(f['formulas'],f['features'],strict=True)]
        if name!='xxhash-coverage-expansion':
            for x,r in zip(f['features'],responses):
                original=infer(models['reverse_subtraction'],x,64)
                if any(r[k]!=v for k,v in original.items()):raise ValueError('Specialist selective behavior changed')
        eligible=[i for i,r in enumerate(responses) if r['status']=='estimate_only']
        errors=[abs(responses[i]['predicted_cells']-y[i]) for i in eligible]
        caps={}
        for c in [32,64,128]:caps[c]=dict(false_accept=sum(responses[i]['predicted_cells']<=c<y[i] for i in eligible),false_reject=sum(y[i]<=c<responses[i]['predicted_cells'] for i in eligible)) if eligible else None
        panels[name]=dict(total=len(y),predicted_count=len(eligible),unresolved=len(y)-len(eligible),conditional_mae=sum(errors)/len(errors) if errors else None,conditional_budget_errors=caps,responses=responses,
                         selective_preservation_verified=name!='xxhash-coverage-expansion')
    pool=json.loads((HERE/'xxhash-application/coverage.json').read_text())['rows']
    full=[infer_routed(models,r['formula'],r['features'],64) for r in pool]
    return dict(scope='Post-hoc routing over consumed data. Abstentions remain unresolved. Exact old selective behavior preserved, not original fallback decisions. No new validation or promotion.',
                model_sha256={k:sha256(p.read_bytes()).hexdigest() for k,p in paths.items()},implementation_sha256=sha256((HERE/'prelut_domain_router.py').read_bytes()).hexdigest(),
                panels=panels,xxhash_complete_pool=dict(total=len(full),predicted_count=sum(r['status']=='estimate_only' for r in full),unresolved=sum(r['status']=='requires_measurement' for r in full)))

if __name__=='__main__':print(json.dumps(replay(),indent=2))
