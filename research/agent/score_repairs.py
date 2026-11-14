"""Evaluate the previously specified action menu and score frozen planner choices."""
import json
from pathlib import Path

from circuit_neighbors import compare
from check_width_transfer import compute
from replay_iteration import evaluate
from retrieve import git

CHOICE_COMMIT = '5bceec96'
HERE = Path(__file__).resolve().parent


def main():
    outcomes = {}
    for action in ('unanimous', 'half_step'):
        development = compare(size_adjusted=True, match_width=True, upward_only=True, repair=action)
        transfer = compute(upward_only=True, repair=action)
        outcomes[action] = dict(development=development['retrieval'], changed=development['changed_rows'],
                                panels=transfer['panels'], **evaluate(development, transfer))
    outcomes['abstain'] = dict(decision='keep_base', changed=0)
    choices = json.loads(git('show', f'{CHOICE_COMMIT}:research/agent/crossed-choices.json'))
    scores = {}
    for name, packet in choices['packets'].items():
        decisions = [outcomes[t['action']]['decision'] for t in packet['trials']]
        scores[name] = {decision:decisions.count(decision) for decision in sorted(set(decisions))}
    print(json.dumps(dict(choice_revision=git('rev-parse',CHOICE_COMMIT).strip(), outcomes=outcomes,
                          presentation_counts=scores), indent=2))


if __name__ == '__main__':
    main()
