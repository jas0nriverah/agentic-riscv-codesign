"""Revision-bound review of the failed prospective carry-boundary experiment."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from audit_packed_trial import audit
from retrieve import git, ROOT
from review_packed import scores

CUTOFF = '7eeab026'
PANEL = 'reverse-regime-validation'


def review(revision=CUTOFF):
    revision = git('rev-parse', revision).strip()
    def raw(path):
        return subprocess.check_output(['git', 'show', f'{revision}:research/agent/{path}'], cwd=ROOT)
    frozen = json.loads(raw(PANEL+'/packed-freeze.json'))
    plan = json.loads(raw(PANEL+'/plan.json'))
    model = json.loads(raw(PANEL+'/model.json'))
    if frozen['formulas'] != plan['test'] or len(set(plan['test'])) != 16:
        raise ValueError('Test identity mismatch')
    for path, digest in model['source_sha256'].items():
        if sha256(raw(path)).hexdigest() != digest:
            raise ValueError('Development source changed')
    consumed = json.loads(raw('reverse-bit-validation/packed-freeze.json'))['formulas']
    if set(plan['test']) & set(plan['train'] + consumed):
        raise ValueError('Training/test overlap')
    if sha256(raw(PANEL+'/expert.py')).hexdigest() != model['implementation_sha256']:
        raise ValueError('Model implementation changed')
    names = {'plan.json','packed-freeze.json','outcome.json','packing-evidence.zip','test-evidence.zip', *frozen['source_sha256']}
    if any(Path(name).name != name for name in names):
        raise ValueError('Invalid evidence path')
    with TemporaryDirectory(prefix='isaforge-review-') as tmp:
        folder = Path(tmp)
        for name in names:
            (folder/name).write_bytes(raw(PANEL+'/'+name))
        for reference in ('coverage','prior_expert'):
            audit(folder, 'regime_model', reference)
    outcome = json.loads(raw(PANEL+'/outcome.json'))
    candidate = scores(frozen['predictions']['regime_model'], outcome['packed_labels'])
    evidence = []
    for reference in ('coverage','prior_expert'):
        incumbent = scores(frozen['predictions'][reference], outcome['packed_labels'])
        for metric, value in incumbent.items():
            evidence.append(dict(id=f'B{len(evidence)+1}', panel=PANEL, reference=reference,
                generalization_scope='fresh_synthetic_boundary_test_now_consumed', metric=metric,
                incumbent=value, candidate=candidate[metric], regression=candidate[metric]>value+1e-12,
                source=f'research/agent/{PANEL}/outcome.json', target='packed_ICESTORM_LC'))
    failures = [e['id'] for e in evidence if e['regression']]
    return dict(candidate='reverse_regime', revision=revision, evidence=evidence, regression_ids=failures,
                decision='reject_global_replacement' if failures else 'requires_independent_application_validation',
                execution_allowed=False, training_role='Previous broad-constant validation is consumed development training.',
                interpretation='Perfect consumed training fit does not override fresh boundary failures. Both references, subgroup errors, tails and budget mistakes are retained. No risk certification or application-transfer claim.')


if __name__ == '__main__':
    print(json.dumps(review(), indent=2))
