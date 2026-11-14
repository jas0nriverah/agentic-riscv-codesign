"""Pinned review separating arithmetic interpolation gains from transfer regressions."""
from hashlib import sha256
import json
from retrieve import git
from review_packed import scores
CUTOFF='dc4bc407d448e25297df511cee57a2f33b6a9e3d'


def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip()
    def raw(path):return git('show',f'{revision}:research/agent/{path}').encode()
    evidence=[]; train_reference=None; test_seen=set()
    for panel,scope in [('arithmetic-packed','related_template_parameters'),('arithmetic-transfer','changed_operator_compositions')]:
        plan=json.loads(raw(panel+'/plan.json')); fraw=raw(panel+'/packed-freeze.json'); f=json.loads(fraw); o=json.loads(raw(panel+'/outcome.json'))
        if sha256(fraw).hexdigest()!=o['freeze_sha256']:raise ValueError('Prediction freeze changed')
        for name,digest in f['source_sha256'].items():
            if sha256(raw(panel+'/'+name)).hexdigest()!=digest:raise ValueError('Training or plan source changed')
        train_raw=raw(panel+'/train.json')
        if train_reference is not None and train_reference!=train_raw:raise ValueError('Training changed across panels')
        train_reference=train_raw
        if f['formulas']!=plan['test'] or len(set(f['formulas']))!=16:raise ValueError('Test identity mismatch')
        if set(plan['train'])&set(f['formulas']) or test_seen&set(f['formulas']):raise ValueError('Training/test or cross-panel overlap')
        test_seen.update(f['formulas'])
        before=scores(f['predictions']['control'],o['packed_labels']);after=scores(f['predictions']['coverage'],o['packed_labels'])
        for metric in before:
            evidence.append(dict(id=f'A{len(evidence)+1}',panel=panel,generalization_scope=scope,metric=metric,incumbent=before[metric],candidate=after[metric],regression=after[metric]>before[metric]+1e-12,source=f'research/agent/{panel}/outcome.json',target='packed_ICESTORM_LC'))
    failed=[r['id'] for r in evidence if r['regression']]
    return dict(candidate='arithmetic_coverage',revision=revision,evidence=evidence,regression_ids=failed,decision='reject_global_replacement' if failed else 'requires_independent_application_validation',execution_allowed=False,interpretation='Separate related synthetic panels; prior panel gains cannot override composition regressions. Packed area is not routed CPU feasibility. Both panels are now consumed for development.')

if __name__=='__main__':print(json.dumps(review(),indent=2))
