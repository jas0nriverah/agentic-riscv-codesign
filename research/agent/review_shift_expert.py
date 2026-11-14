"""Time-pinned review: passing synthetic gates is not production approval."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from retrieve import git, ROOT
from review_packed import scores
from shift_expert import route
from application_coverage import audit as coverage_audit
CUTOFF='cb64d082'


def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip()
    def raw(path):return subprocess.check_output(['git','show',f'{revision}:research/agent/{path}'],cwd=ROOT)
    expert=raw('shift_expert.py');expert_hash=sha256(expert).hexdigest()
    if expert!=(Path(__file__).parent/'shift_expert.py').read_bytes():raise ValueError('Local expert differs from reviewed implementation')
    evidence=[];seen=set();remaining=[]
    for panel in ('shift-expert-validation','shift-input-validation'):
        fraw=raw(panel+'/packed-freeze.json');f=json.loads(fraw);o=json.loads(raw(panel+'/outcome.json'));plan=json.loads(raw(panel+'/plan.json'))
        if sha256(fraw).hexdigest()!=o['freeze_sha256']:raise ValueError('Freeze changed')
        if f['expert_sha256']!=expert_hash or plan['expert_sha256']!=expert_hash:raise ValueError('Expert identity mismatch')
        for name,digest in f['source_sha256'].items():
            if sha256(raw(panel+'/'+name)).hexdigest()!=digest:raise ValueError('Plan/source hash mismatch')
        if f['formulas']!=plan['formulas'] or seen&set(f['formulas']):raise ValueError('Panel identity or overlap mismatch')
        seen.update(f['formulas'])
        expected=route(f['formulas'],f['predictions']['control'],f['predictions']['coverage'])
        if expected!=f['predictions']['routed']:raise ValueError('Routed predictions differ')
        before=scores(f['predictions']['control'],o['packed_labels']);after=scores(expected,o['packed_labels'])
        for metric in before:
            row=dict(id=f'S{len(evidence)+1}',panel=panel,metric=metric,incumbent=before[metric],candidate=after[metric],regression=after[metric]>before[metric]+1e-12,source=f'research/agent/{panel}/outcome.json',generalization_scope='related_synthetic_circuits',target='packed_ICESTORM_LC')
            evidence.append(row)
            if ('false_accept' in metric or 'false_reject' in metric) and after[metric]:remaining.append(dict(evidence_id=row['id'],panel=panel,metric=metric,count=after[metric]))
    application=json.loads(raw('heatshrink-transfer/applicability.json'))
    if application['expert_sha256']!=expert_hash:raise ValueError('Application expert identity mismatch')
    for name,digest in application['source_sha256'].items():
        if Path(name).name!=name or sha256(raw('heatshrink-transfer/'+name)).hexdigest()!=digest:
            raise ValueError('Application source hash mismatch')
    if sha256(raw('heatshrink_applicability.py')).hexdigest()!=application['script_sha256']:
        raise ValueError('Application extraction script changed')
    coverage=coverage_audit(application)
    evidence.append(dict(id='APP1',metric='structural_applicability',source='research/agent/heatshrink-transfer/applicability.json',
                         generalization_scope='new_application_static_extraction',regression=False,**coverage))
    failed=[r['id'] for r in evidence if r['regression']]
    return dict(candidate='shift_expert',revision=revision,evidence=evidence,regression_ids=failed,remaining_budget_errors=remaining,decision='reject_global_replacement' if failed else 'requires_independent_application_validation',execution_allowed=False,application_evidence=dict(jsmn='consumed and contains semantic training equivalent; not independent',new_application_test='no_eligible_computations',heatshrink=coverage),interpretation='Two synthetic panels pass nonregression, but shared unsafe decisions remain. No production approval or feasibility certification.')

if __name__=='__main__':print(json.dumps(review(),indent=2))
