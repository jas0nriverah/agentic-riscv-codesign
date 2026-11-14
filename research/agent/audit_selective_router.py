"""Audit selective outcomes without treating missing predictions as successes."""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile
import joblib
from prelut_selective_inference import infer
from prelut_domain_router import infer_routed
from prelut_compact_features import features

HERE=Path(__file__).resolve().parent;OUT=HERE/'prelut-router-validation'

def summarize(seq,labels,indices):
    if not indices:return dict(count=0,mae=None,worst_under=None,worst_over=None,budget_errors=None)
    p=[seq[i]['predicted_cells'] for i in indices];y=[labels[i] for i in indices]
    return dict(count=len(indices),mae=sum(abs(a-b) for a,b in zip(p,y))/len(p),worst_under=max(0,max(b-a for a,b in zip(p,y))),worst_over=max(0,max(a-b for a,b in zip(p,y))),budget_errors={str(c):dict(false_accept=sum(a<=c<b for a,b in zip(p,y)),false_reject=sum(b<=c<a for a,b in zip(p,y))) for c in [32,64,128]})

def audit():
    raw=(OUT/'packed-freeze.json').read_bytes();f=json.loads(raw);o=json.loads((OUT/'outcome.json').read_text());s=json.loads((OUT/'selective-freeze.json').read_text());plan=json.loads((OUT/'plan.json').read_text())
    if sha256(raw).hexdigest()!=o['freeze_sha256']:raise ValueError('Freeze changed')
    for n,h in f['source_sha256'].items():
        if sha256((OUT/n).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    for n,h in plan['source_sha256'].items():
        if sha256((HERE/n).read_bytes()).hexdigest()!=h:raise ValueError('Implementation/source changed')
    models={k:joblib.load(OUT/(k+'.joblib')) for k in ['reverse_subtraction','expanded_arithmetic']}
    with ZipFile(OUT/'packing-evidence.zip') as packed,ZipFile(OUT/'feature-evidence.zip') as pre,ZipFile(OUT/'test-evidence.zip') as full:
        for i,y in enumerate(o['packed_labels']):
            cells=json.loads(packed.read(f'test/labels/{i}/packed.json'))['modules']['top']['cells'];count=sum(c['type']=='ICESTORM_LC' for c in cells.values())
            logged=int(re.search(r'ICESTORM_LC:\s+(\d+)/',packed.read(f'test/labels/{i}/pack.log').decode()).group(1))
            if y!=count or y!=logged:raise ValueError('Label mismatch')
            if pre.read(f'{i}/candidate.v')!=full.read(f'labels/{i}/candidate.v'):raise ValueError('RTL mismatch')
            if features(json.loads(pre.read(f'{i}/gates.json'))['modules']['candidate'])[:8]!=f['features'][i]:raise ValueError('Feature mismatch')
    replay={k:[infer(m,v,64) for v in f['features']] for k,m in models.items()}
    replay['routed']=[infer_routed(models,form,v,64) for form,v in zip(f['formulas'],f['features'])]
    if replay!=s['responses']:raise ValueError('Response replay mismatch')
    reports={};labels=o['packed_labels']
    for name,seq in replay.items():
        eligible=[i for i,r in enumerate(seq) if r['status']=='estimate_only'];abstain=[i for i in range(16) if i not in eligible]
        selected=sorted(abstain,key=lambda i:sha256(f['formulas'][i].encode()).hexdigest())[:4]
        if [f['formulas'][i] for i in selected]!=s['policies'][name]:raise ValueError('Policy mismatch')
        reports[name]=dict(predicted_count=len(eligible),abstained_count=len(abstain),conditional=summarize(seq,labels,eligible),
            groups={str(g):summarize(seq,labels,[i for i in eligible if i//4==g]) for g in range(4)},
            measurement_budget=dict(used=len(selected),unresolved=len(abstain)-len(selected),measured_indices=selected,estimated_count=len(eligible)))
    common={}
    for ref in models:
        indices=[i for i in range(16) if replay[ref][i]['status']==replay['routed'][i]['status']=='estimate_only']
        common[ref]=dict(indices=indices,reference=summarize(replay[ref],labels,indices),routed=summarize(replay['routed'],labels,indices))
    return dict(arms=reports,common_predicted_comparisons=common,rtl_checks=o['rtl_checks'],hashes_and_archives_verified=True,responses_and_policies_replayed=True,
                scope='Fresh synthetic selective evaluation. Conditional accuracy excludes abstentions; measurement reveals consume archived labels, no new learning or certified decisions.')

if __name__=='__main__':print(json.dumps(audit(),indent=2))
