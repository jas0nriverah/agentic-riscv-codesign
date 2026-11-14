"""Revision-pinned addition evidence; different tests retain separate scopes."""
from hashlib import sha256
from io import BytesIO
import json
import subprocess
from zipfile import ZipFile
from retrieve import git,ROOT
from prelut_learned_router import score

CUTOFF='b49ca83a'

def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip()
    def raw(p):return subprocess.check_output(['git','show',f'{revision}:research/agent/{p}'],cwd=ROOT)
    def read(p):return json.loads(raw(p))
    evidence=[];coverage={};panels={}
    for name,expected,scope,variant in [
        ('chained-add-validation',16,'fresh_synthetic_transfer_now_consumed','targeted_addition'),
        ('lz4-validation',6,'label_blind_application_adaptation_now_consumed','commuted_addition'),
        ('commuted-add-boundary',16,'fresh_synthetic_boundary_stress_now_consumed','commuted_addition')]:
        freeze=read(name+'/packed-freeze.json');outcome=read(name+'/outcome.json');target=read(name+'/targeted-freeze.json');plan=read(name+'/plan.json')
        if sha256(raw(name+'/packed-freeze.json')).hexdigest()!=outcome['freeze_sha256']:raise ValueError('Measurement freeze changed')
        for path,h in freeze['source_sha256'].items():
            if sha256(raw(name+'/'+path)).hexdigest()!=h:raise ValueError('Frozen feature source changed')
        for path,h in target['source_sha256'].items():
            if sha256(raw(name+'/'+path)).hexdigest()!=h:raise ValueError('Frozen target source changed')
        for path,h in plan['source_sha256'].items():
            if sha256(raw(path)).hexdigest()!=h:raise ValueError('Planned source changed')
        recorded=read(name+'/audit.json')
        if sha256(raw(name+'/targeted-freeze.json')).hexdigest()!=recorded['targeted_freeze_sha256']:raise ValueError('Target response freeze changed')
        y=outcome['packed_labels']
        if len(y)!=expected or len(freeze['formulas'])!=expected or freeze['formulas']!=plan['test']:raise ValueError('Panel identity mismatch')
        with ZipFile(BytesIO(raw(name+'/packing-evidence.zip'))) as z:
            for i,label in enumerate(y):
                cells=json.loads(z.read(f'test/labels/{i}/packed.json'))['modules']['top']['cells']
                if sum(c['type']=='ICESTORM_LC' for c in cells.values())!=label:raise ValueError('Target count mismatch')
        if name in ('lz4-validation','commuted-add-boundary'):
            seq=target['responses']
            if name=='lz4-validation':
                changed=[i for i in range(expected) if seq['candidate'][i]['expert']!=seq['reference'][i]['expert']]
                groups={'commuted':changed,'other':[i for i in range(expected) if i not in changed]}
            else:groups={f'template{g}':list(range(g*4,g*4+4)) for g in range(4)}
        else:
            seq=dict(reference=read(name+'/selective-freeze.json')['responses']['routed'],candidate=target['responses'])
            groups={f'template{g}':list(range(g*4,g*4+4)) for g in range(4)}
        for rows in seq.values():
            if len(rows)!=expected:raise ValueError('Missing responses')
            for r in rows:
                if r['status']=='requires_measurement':
                    if r['predicted_cells'] is not None or r['estimated_within_budget'] is not None:raise ValueError('Abstention contains estimate')
                elif r['status']!='estimate_only':raise ValueError('Unknown response status')
        scores={arm:score(rows,y) for arm,rows in seq.items()}
        common=sorted(set(scores['reference'].get('indices',[]))&set(scores['candidate'].get('indices',[])))
        coverage[name]={arm:dict(predicted_count=s['predicted'],abstained_count=s['abstained']) for arm,s in scores.items()}
        for group,idx in dict(pooled=list(range(expected)),**groups).items():
            idx=[i for i in idx if i in common]
            m={arm:score([rows[i] for i in idx],[y[i] for i in idx])['metrics'] for arm,rows in seq.items()}
            for metric,value in m['reference'].items():
                evidence.append(dict(id=f'A{len(evidence)+1}',panel=name,variant=variant,group=group,metric=metric,incumbent=value,candidate=m['candidate'][metric],
                    regression=m['candidate'][metric]>value+1e-12,reference='frozen_prior_router',denominator=len(idx),generalization_scope=scope,
                    source=f'research/agent/{name}/outcome.json',target='packed_ICESTORM_LC'))
        panels[name]=dict(variant=variant,scope=scope,total=expected,rtl_checks=outcome['rtl_checks'])
    inventory=read('lz4-application/inventory.json')
    return dict(candidate='addition_pipeline',revision=revision,evidence=evidence,coverage=coverage,panels=panels,
        regression_ids=[e['id'] for e in evidence if e['regression']],decision='reject_unrestricted_commuted_extension' if any(e['regression'] for e in evidence) else 'requires_broader_validation',execution_allowed=False,
        application=dict(pool_count=inventory['pool_count'],novel_count=inventory['novel_count'],measured_count=6,changed_case_count=len(changed),source_inspected_before_extension=True,elf_executed=False),
        related_sources=['research/agent/chained-add-coverage/fit-outcome.json','research/agent/lz4-application/inventory.json'],
        interpretation='Earlier gains do not override fresh shift30/31 subgroup regressions. Reject unrestricted commuted extension; no deployment approval. Separate16-case synthetic and6-case application-adaptation panels; do not pool them as22 independent application trials. Only two LZ4 cases change. Global replacement previously worsened overprediction; targeted routing was a post-hoc development repair. No calibrated safety, decoder correctness, CPU speedup or published-research superiority claim.')

if __name__=='__main__':print(json.dumps(review(),indent=2))
