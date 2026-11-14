"""Identity-bound comparator review: retain both gains and failed transfer endpoints."""
from hashlib import sha256
from io import BytesIO
import json
import subprocess
from zipfile import ZipFile
from retrieve import git, ROOT
from review_packed import scores

CUTOFF='d6c32987'


def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip()
    def raw(path):
        return subprocess.check_output(['git','show',f'{revision}:research/agent/{path}'],cwd=ROOT)
    training_raw=raw('comparator-coverage/training.json')
    training=json.loads(training_raw)
    train_reference=raw('comparator-coverage/train.json')
    compact=json.loads(train_reference)
    if compact['training_sha256']!=sha256(training_raw).hexdigest():
        raise ValueError('Training evidence identity mismatch')
    if compact['packed_labels']!=[r['packed_logic_cells'] for r in training['training']]:
        raise ValueError('Training label mismatch')
    evidence=[];seen=set();remaining=[]
    for panel,scope in [('comparator-coverage','related_template_parameters'),('comparator-transfer','changed_operator_compositions')]:
        plan_raw=raw(panel+'/plan.json');plan=json.loads(plan_raw)
        fraw=raw(panel+'/packed-freeze.json');f=json.loads(fraw);o=json.loads(raw(panel+'/outcome.json'))
        if sha256(fraw).hexdigest()!=o['freeze_sha256']:raise ValueError('Freeze changed')
        for name,digest in f['source_sha256'].items():
            if name not in ('plan.json','train.json') or sha256(raw(panel+'/'+name)).hexdigest()!=digest:
                raise ValueError('Frozen source changed')
        if raw(panel+'/train.json')!=train_reference:raise ValueError('Training changed')
        if plan['train']!=[r['formula'] for r in training['training']]:raise ValueError('Training formula mismatch')
        if panel=='comparator-transfer':
            if plan['training_sha256']!=sha256(training_raw).hexdigest():raise ValueError('Transfer training mismatch')
            if plan['implementation_sha256']!=sha256(raw('comparator_coverage.py')).hexdigest():raise ValueError('Implementation changed')
        elif training['plan_sha256']!=sha256(plan_raw).hexdigest():raise ValueError('Training plan changed')
        if f['formulas']!=plan['test'] or len(set(plan['test']))!=16:raise ValueError('Validation identity mismatch')
        if set(plan['test'])&set(plan['train']) or seen&set(plan['test']):raise ValueError('Panel overlap')
        seen.update(plan['test'])
        if f['training_rows']!={'control':1937,'coverage':1953}:raise ValueError('Unexpected training counts')
        with ZipFile(BytesIO(raw(panel+'/packing-evidence.zip'))) as archive:
            for i,y in enumerate(o['packed_labels']):
                net=json.loads(archive.read(f'test/labels/{i}/packed.json'))
                if sum(c['type']=='ICESTORM_LC' for c in net['modules']['top']['cells'].values())!=y:
                    raise ValueError('Packed target archive mismatch')
        before=scores(f['predictions']['control'],o['packed_labels']);after=scores(f['predictions']['coverage'],o['packed_labels'])
        for metric in before:
            row=dict(id=f'Q{len(evidence)+1}',panel=panel,generalization_scope=scope,metric=metric,
                     incumbent=before[metric],candidate=after[metric],regression=after[metric]>before[metric]+1e-12,
                     source=f'research/agent/{panel}/outcome.json',target='packed_ICESTORM_LC')
            evidence.append(row)
            if ('false_accept' in metric or 'false_reject' in metric) and after[metric]:
                remaining.append(dict(evidence_id=row['id'],panel=panel,metric=metric,count=after[metric]))
    failed=[r['id'] for r in evidence if r['regression']]
    return dict(candidate='comparator_coverage',revision=revision,evidence=evidence,regression_ids=failed,
                remaining_budget_errors=remaining,decision='reject_global_replacement' if failed else 'requires_independent_application_validation',
                execution_allowed=False,interpretation='Initial related-template gains do not override changed-composition subgroup, underprediction or budget regressions. Both panels are consumed; neither is application validation. Archive consistency is not full formal equivalence or hardware feasibility certification.')

if __name__=='__main__':print(json.dumps(review(),indent=2))
