import json
from pathlib import Path
from multiplier_error_audit import mistake_caps


def test_inclusive_budget_boundaries():
    assert mistake_caps(3.2, 3, 5) == {'false_acceptance': [], 'false_rejection': [3]}
    assert mistake_caps(2, 3, 5) == {'false_acceptance': [2], 'false_rejection': []}
    assert mistake_caps(3, 3, 5) == {'false_acceptance': [], 'false_rejection': []}


def test_saved_replay_and_separate_roles():
    root = Path(__file__).parent
    data = json.loads((root/'multiplier-error-audit/outcome.json').read_text())
    original = json.loads((root/'xxhash-current-coverage/outcome.json').read_text())
    reference = {r['formula']: r for r in original['rows'] if r['operation'] == 'mul'}
    assert len(reference) == len(data['rows']) == 6
    for r in data['rows']:
        old = reference[r['formula']]
        assert (r['role'], r['label'], r['prediction']) == (old['role'], old['label'], old['response']['predicted_cells'])
        assert abs(r['positive_base'] + r['residual_correction'] - r['prediction']) < 1e-10
        assert r['mistakes'] == mistake_caps(r['prediction'], r['label'])
        assert len(r['leaf_training_counts']) == 64
        assert min(r['leaf_training_counts']) >= 2
    assert data['by_role']['training']['circuits'] == 4
    assert data['by_role']['consumed_evaluation']['circuits'] == 2
    assert data['by_role']['consumed_evaluation']['false_acceptance_pairs'] == 14
    assert data['by_role']['consumed_evaluation']['false_rejection_pairs'] == 16
