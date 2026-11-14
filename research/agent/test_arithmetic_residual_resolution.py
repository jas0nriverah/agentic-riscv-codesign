import json
from pathlib import Path
import joblib
import numpy as np
from arithmetic_residual_resolution import budget_regressions, training

HERE=Path(__file__).parent


def test_budget_audit_detects_each_boundary_direction():
    def row(p):return dict(status='estimate_only',predicted_cells=p)
    assert budget_regressions([row(3)],[row(2)],[3]) == [dict(cap=2,metric='false_acceptance',reference=0,candidate=1)]
    assert budget_regressions([row(3)],[row(3.1)],[3]) == [dict(cap=3,metric='false_rejection',reference=0,candidate=1)]
    assert budget_regressions([row(2)],[row(3)],[3]) == []


def test_frozen_components_and_training_identity():
    original=joblib.load(HERE/'xxhash-coverage-expansion/models.joblib')
    candidate=joblib.load(HERE/'arithmetic-residual-resolution/models.joblib')
    forms,x,y=training()
    a=original['residual'].get_params();b=candidate['residual'].get_params()
    assert {k:(a[k],b[k]) for k in a if a[k]!=b[k]} == {'min_samples_leaf':(2,1)}
    assert np.array_equal(original['positive'].predict(x),candidate['positive'].predict(x))
    for name in ('low','high'):assert np.array_equal(original[name],candidate[name])
    outcome=json.loads((HERE/'arithmetic-residual-resolution/outcome.json').read_text())
    assert forms==outcome['training_formulas'] and len(set(forms))==80
    assert outcome['fit_count']==1 and not outcome['production_promotion']
    for panel in outcome['results']:
        assert not set(forms)&set(json.loads((HERE/panel/'packed-freeze.json').read_text())['formulas'])


def test_saved_gate_and_large_cap_replay():
    outcome=json.loads((HERE/'arithmetic-residual-resolution/outcome.json').read_text())
    assert outcome['passed_gate'] and not outcome['regressions']
    assert len(outcome['results'])==7
    for panel,r in outcome['results'].items():
        labels=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels']
        assert [a['status'] for a in r['responses']['reference']]==[a['status'] for a in r['responses']['candidate']]
        for group in r['comparisons'].values():
            idx=group['indices'];seq=r['responses']
            assert budget_regressions([seq['reference'][i] for i in idx],[seq['candidate'][i] for i in idx],[labels[i] for i in idx])==group['budget_regressions']==[]
            assert all(group['metrics']['candidate']['metrics'][k]<=v+1e-12 for k,v in group['metrics']['reference']['metrics'].items())
