"""Compile one evidence-grounded boundary acquisition proposal and forecast its cost."""
import json
from statistics import mean, median
from retrieve import Index, REVISION, git

BASE = 'results/control-sharing-coverage'


def record(name):
    return json.loads(git('show', f'{REVISION}:{name}'))


def propose():
    query = 'unsafe 129/130/129 profile measured new costs'
    hits = Index(include_tables=True).search(query, 'hybrid')
    diagnostics = record(f'{BASE}/failure-diagnostics.json')
    outcome = record(f'{BASE}/incomplete-outcome.json')
    completion = record(f'{BASE}-validation/completion.json')
    matched = {}
    for profile in diagnostics['measured_profile_characterization']:
        matched[profile['consumed_selected_index']] = [
            item['actual_lut4'] for item in profile['matching_new_training']]
    costs = matched[51]
    if any(matched[index] != costs for index in (53, 55)):
        raise ValueError('Different support across unsafe targets')
    citation = next((h for h in hits if h['path'] == f'{BASE}/README.md'
                     and 'Unsafe actual' in h['text']
                     and f"|{','.join(map(str, costs))}|" in h['text']), None)
    if citation is None:
        return {'status': 'insufficient_evidence', 'query': query, 'retrieved': hits}
    jobs = completion['native_worker_jobs']
    durations = [job['native_elapsed_seconds'] for job in jobs
                 if job['stage'] == 'label' and job['returncode'] == 0]
    coverage = outcome['label_coverage']
    if len(durations) != coverage['complete']:
        raise ValueError('Label timing count differs from completion receipt')
    accounting = outcome['native_accounting']
    prior_phases = accounting['total_summed_worker_seconds'] - completion['summed_worker_native_seconds']
    proof = sum(job['native_elapsed_seconds'] for job in jobs if job['stage'] == 'verify')
    forecasts = {name: prior_phases + proof + estimate * coverage['requested']
                 for name, estimate in [('median', median(durations)), ('mean', mean(durations))]}
    limit = accounting['process_limit_seconds']
    return {
        'revision': REVISION, 'query': query, 'citation': citation,
        'sources': [f'{BASE}/failure-diagnostics.json', f'{BASE}/incomplete-outcome.json',
                    f'{BASE}-validation/completion.json'],
        'observed_training_costs_lut4': costs, 'observed_repaired_profile_costs': matched[36],
        'hypothesis': 'Paired training circuits spanning both sides of 128 LUT4 may distinguish unsafe control from feasible sharing.',
        'single_change': 'Vary the outer AND/OR operand and control polarity in paired acquisition templates.',
        'support_gate': 'Require measured examples on both sides within the target control bin before fitting.',
        'rejection_criteria': 'Reject for new budget mistakes, failed retained accuracy gates or incomplete fresh populations.',
        'forecast_basis': 'Repeat prior phase sizes and recorded feature, training and proof costs. Extrapolate completed fresh label durations to the full panel. Order and censoring limit precision.',
        'fresh_labels_forecast': coverage['requested'], 'observed_durations': len(durations),
        'forecast_worker_seconds': forecasts, 'budget_worker_seconds': limit,
        'status': 'budget_forecast_exceeded' if max(forecasts.values()) > limit else 'requires_preregistration',
        'fits_launched': 0, 'native_jobs_launched': 0,
    }


if __name__ == '__main__':
    print(json.dumps(propose(), indent=2))
