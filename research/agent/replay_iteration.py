"""Replay the frozen upward-correction iteration and emit feedback for a planner."""
import json
import subprocess
import sys
from pathlib import Path

from proposal_context import packet
from retrieve import REVISION, git

HERE = Path(__file__).resolve().parent
PROPOSAL_COMMIT = '8c5a356f'
RESULT_COMMIT = '40e68db6'


def saved(commit, name):
    return json.loads(git('show', f'{commit}:research/agent/{name}.json'))


def replay(script, expected):
    output = subprocess.check_output([sys.executable, str(HERE / script), '--upward-only'],
                                     text=True, timeout=60)
    result = json.loads(output)
    if result != saved(RESULT_COMMIT, expected):
        raise ValueError(f'Replay differs from {expected}')
    return result


def evaluate(dev, transfer):
    base, trial = dev['baseline'], dev['retrieval']
    gates = []
    def check(name, actual, reference, passed):
        gates.append(dict(name=name, actual=actual, reference=reference, passed=bool(passed)))
    for metric, strict in [('group_macro_mae', True), ('worst_underestimate', False)]:
        actual, reference = trial[metric], base[metric]
        check(metric, actual, reference, actual < reference if strict else actual <= reference)
    check('development_cap_counts', trial['caps'], base['caps'], trial['caps'] == base['caps'])
    for name, count in [('research-baselines',192), ('application-transfer',327), ('arithmetic-stress',32)]:
        panel = transfer['panels'][name]
        if panel['count'] != count:
            raise ValueError(f'Incomplete panel {name}')
        actual, reference = panel['width']['pooled_mae'], panel['base']['pooled_mae']
        check(name + '/pooled_mae', actual, reference, actual <= reference)
    failed = [g for g in gates if not g['passed']]
    return dict(decision='reject' if failed else 'eligible_for_independent_validation',
                gates=gates, feedback=failed)


def main():
    proposal = saved(PROPOSAL_COMMIT, 'upward-proposal')
    context = saved(PROPOSAL_COMMIT, 'width-context')
    if context != packet(context['candidate'], context['revision']):
        raise ValueError('Frozen proposal context differs from evidence replay')
    known = {item['id'] for item in context['evidence']}
    if not set(proposal['evidence'].values()) <= known:
        raise ValueError('Unresolved proposal citation')
    dev = replay('circuit_neighbors.py', 'upward-development')
    transfer = replay('check_width_transfer.py', 'upward-transfer')
    if dev['revision'] != REVISION or transfer['revision'] != REVISION:
        raise ValueError('Unexpected data revision')
    return dict(proposal_commit=git('rev-parse', PROPOSAL_COMMIT).strip(),
                results_commit=git('rev-parse', RESULT_COMMIT).strip(),
                evidence_revision=context['revision'], cited_evidence=proposal['evidence'],
                development_rows=dev['cases'], changed_rows=dev['changed_rows'],
                **evaluate(dev, transfer))


if __name__ == '__main__':
    print(json.dumps(main(), indent=2))
