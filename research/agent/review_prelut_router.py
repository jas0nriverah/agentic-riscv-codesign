"""Revision-bound selective review with explicit common-case denominators."""
from hashlib import sha256
from io import BytesIO
import json
import math
import subprocess
from zipfile import ZipFile
from retrieve import git, ROOT

CUTOFF='0d7c78ac'
PANEL='prelut-router-validation'


def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip()
    def raw(path):return subprocess.check_output(['git','show',f'{revision}:research/agent/{path}'],cwd=ROOT)
    fraw=raw(PANEL+'/packed-freeze.json');f=json.loads(fraw);o=json.loads(raw(PANEL+'/outcome.json'))
    if sha256(fraw).hexdigest()!=o['freeze_sha256']:raise ValueError('Freeze changed')
    for name,h in f['source_sha256'].items():
        if '/' in name or sha256(raw(PANEL+'/'+name)).hexdigest()!=h:raise ValueError('Frozen source changed')
    plan=json.loads(raw(PANEL+'/plan.json'))
    if plan['test']!=f['formulas'] or len(set(f['formulas']))!=16:raise ValueError('Test identity mismatch')
    s=json.loads(raw(PANEL+'/selective-freeze.json'));y=o['packed_labels']
    with ZipFile(BytesIO(raw(PANEL+'/packing-evidence.zip'))) as archive:
        for i,label in enumerate(y):
            cells=json.loads(archive.read(f'test/labels/{i}/packed.json'))['modules']['top']['cells']
            if sum(c['type']=='ICESTORM_LC' for c in cells.values())!=label:raise ValueError('Packed target mismatch')
    coverage={}
    for name,seq in s['responses'].items():
        if len(seq)!=16:raise ValueError('Incomplete responses')
        predicted=[];abstained=[]
        for i,r in enumerate(seq):
            if r['status']=='requires_measurement':
                if r['predicted_cells'] is not None or r['estimated_within_budget'] is not None:raise ValueError('Abstention contains a verdict')
                abstained.append(i)
            elif r['status']=='estimate_only':
                p=r['predicted_cells']
                if type(p) not in (int,float) or not math.isfinite(p) or p<0:raise ValueError('Invalid estimate')
                predicted.append(i)
            else:raise ValueError('Unknown response status')
        expected=[f['formulas'][i] for i in sorted(abstained,key=lambda i:sha256(f['formulas'][i].encode()).hexdigest())[:4]]
        if expected!=s['policies'][name]:raise ValueError('Measurement queue changed')
        coverage[name]=dict(predicted_count=len(predicted),abstained_count=len(abstained),measurements=len(expected),unresolved_after_measurements=len(abstained)-len(expected))
    def metrics(seq,indices):
        p=[seq[i]['predicted_cells'] for i in indices];truth=[y[i] for i in indices]
        if not indices:return {}
        result=dict(mae=sum(abs(a-b) for a,b in zip(p,truth))/len(p),worst_under=max(0,max(b-a for a,b in zip(p,truth))),worst_over=max(0,max(a-b for a,b in zip(p,truth))))
        for cap in [32,64,128]:
            result[f'cap{cap}_false_accept']=sum(a<=cap<b for a,b in zip(p,truth));result[f'cap{cap}_false_reject']=sum(b<=cap<a for a,b in zip(p,truth))
        for g in range(4):
            subset=[i for i in indices if i//4==g]
            if subset:result[f'template_{g}_mae']=sum(abs(seq[i]['predicted_cells']-y[i]) for i in subset)/len(subset)
        return result
    evidence=[]
    for ref in ['reverse_subtraction','expanded_arithmetic']:
        indices=[i for i in range(16) if s['responses'][ref][i]['status']==s['responses']['routed'][i]['status']=='estimate_only']
        before=metrics(s['responses'][ref],indices);after=metrics(s['responses']['routed'],indices)
        for metric,value in before.items():
            evidence.append(dict(id=f'T{len(evidence)+1}',panel=PANEL,reference=ref,metric=metric,incumbent=value,candidate=after[metric],
                regression=after[metric]>value+1e-12,denominator=sum(i//4==int(metric.split('_')[1]) for i in indices) if metric.startswith('template_') else len(indices),common_indices=indices,
                generalization_scope='fresh_synthetic_selective_test_now_consumed',source=f'research/agent/{PANEL}/outcome.json',target='packed_ICESTORM_LC'))
    failed=[e['id'] for e in evidence if e['regression']]
    return dict(candidate='prelut_router',revision=revision,evidence=evidence,regression_ids=failed,coverage=coverage,
        decision='reject_global_replacement' if failed else 'requires_independent_application_validation',execution_allowed=False,
        related_sources=['research/agent/xxhash-application/outcome.json','research/agent/xxhash-coverage-expansion/outcome.json','research/agent/prelut-fresh-validation/outcome.json'],
        interpretation='Compare only common predicted cases; never score abstentions as correct. Twelve estimates plus four measurements are not sixteen ML predictions. Prior synthetic gains, original application failure and consumed training expansion have different scopes. This review verifies archived response metrics, not statistical safety or whole-application execution.')

if __name__=='__main__':print(json.dumps(review(),indent=2))
