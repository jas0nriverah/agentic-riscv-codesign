"""Verify new training evidence and replay post-hoc syntax-scoped expert."""
from hashlib import sha256
import json
from pathlib import Path
import joblib
import audit_selective_router as evidence
from chained_add_coverage import HERE,OUT,PANELS,check
from chained_add_router import infer_targeted
from prelut_domain_router import infer_routed
from prelut_learned_router import score


def audit():
    plan=check();evidence.OUT=OUT;verified=evidence.audit()
    fit=json.loads((OUT/'fit-outcome.json').read_text())
    if sha256((OUT/'models.joblib').read_bytes()).hexdigest()!=fit['models_sha256']:raise ValueError('Model changed')
    addition=joblib.load(OUT/'models.joblib');old={k:joblib.load(OUT/(k+'.joblib')) for k in ['reverse_subtraction','expanded_arithmetic']}
    results={};failures=[]
    for panel in PANELS:
        f=json.loads((HERE/panel/'packed-freeze.json').read_text());y=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels']
        baseline=[infer_routed(old,s,v,64) for s,v in zip(f['formulas'],f['features'],strict=True)]
        candidate=[infer_targeted(old,addition,s,v) for s,v in zip(f['formulas'],f['features'],strict=True)]
        if baseline!=fit['results'][panel]['responses']['reference']:raise ValueError('Reference replay changed')
        b=score(baseline,y);a=score(candidate,y)
        if b.get('indices',[])!=a.get('indices',[]):raise ValueError('Changed coverage; do not compare conditional metrics directly')
        bad=[k for k,v in b['metrics'].items() if a['metrics'][k]>v+1e-12];groups={}
        group_ids=sorted(set(s.split('(')[0] for s in f['formulas'])) if panel=='xxhash-coverage-expansion' else range(4)
        for g in group_ids:
            idx=[i for i,s in enumerate(f['formulas']) if (s.split('(')[0] if panel=='xxhash-coverage-expansion' else i//4)==g]
            before=score([baseline[i] for i in idx],[y[i] for i in idx]);after=score([candidate[i] for i in idx],[y[i] for i in idx]);groups[str(g)]=dict(reference=before,candidate=after)
            bad.extend(f'group{g}:{k}' for k,v in before['metrics'].items() if after['metrics'][k]>v+1e-12)
        failures.extend(f'{panel}:{k}' for k in bad)
        results[panel]=dict(reference=b,candidate=a,groups=groups,regressions=bad,responses=candidate)
    return dict(scope='Post-hoc scope restriction after consumed-panel regression. No new fits, fresh validation or promotion.',training_evidence=dict(rtl_checks=verified['rtl_checks'],hashes_and_archives_verified=verified['hashes_and_archives_verified'],responses_and_policies_replayed=verified['responses_and_policies_replayed']),
        router_sha256=sha256((HERE/'chained_add_router.py').read_bytes()).hexdigest(),models_sha256=fit['models_sha256'],results=results,regressions=failures,ready_for_frozen_fresh_validation=not failures)

if __name__=='__main__':
    result=audit()
    with (OUT/'targeted-replay.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    for p,r in result['results'].items():print(p,r['reference']['metrics']['mae'],r['candidate']['metrics']['mae'],r['regressions'])
    print(result['training_evidence'])
