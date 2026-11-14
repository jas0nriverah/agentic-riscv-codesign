"""Diagnose saved multiplier errors without fitting or consuming fresh labels."""
from hashlib import sha256
import json
from pathlib import Path
import joblib
from prelut_selective_inference import infer

HERE = Path(__file__).resolve().parent


def mistake_caps(prediction, label, maximum=2048):
    """Inclusive hardware acceptance; enumerate circuit-cap pairs, not circuits."""
    return {
        'false_acceptance': [c for c in range(1, maximum + 1) if prediction <= c < label],
        'false_rejection': [c for c in range(1, maximum + 1) if label <= c < prediction],
    }


def run():
    sources = ['xxhash-current-coverage/outcome.json', 'xxhash-application/coverage.json',
               'xxhash-coverage-expansion/models.joblib', 'prelut_selective_inference.py']
    saved = json.loads((HERE / sources[0]).read_text())
    raw = {r['formula']: r['features'] for r in json.loads((HERE / sources[1]).read_text())['rows']}
    model = joblib.load(HERE / sources[2])
    rows = []
    for row in saved['rows']:
        if row['operation'] != 'mul':
            continue
        formula = row['formula']; x = raw[formula]
        response = infer(model, x, 64)
        if response['predicted_cells'] != row['response']['predicted_cells']:
            raise ValueError('Prediction replay mismatch')
        base = max(0., float(model['positive'].predict([x])[0]))
        correction = float(model['residual'].predict([x])[0])
        leaves = [tree.tree_.n_node_samples[tree.apply([x])[0]].item() for tree in model['residual'].estimators_]
        p = response['predicted_cells']; y = row['label']
        rows.append(dict(formula=formula, role=row['role'], raw_features=x, label=y,
                         prediction=p, positive_base=base, residual_correction=correction,
                         remaining_residual=y-p, absolute_percentage_error=100*abs(p-y)/y,
                         leaf_training_counts=leaves, mistakes=mistake_caps(p, y)))
    by_role = {}
    for role in ('training', 'consumed_evaluation'):
        subset = [r for r in rows if r['role'] == role]
        by_role[role] = dict(circuits=len(subset), mae=sum(abs(r['remaining_residual']) for r in subset)/len(subset),
                            mape=sum(r['absolute_percentage_error'] for r in subset)/len(subset),
                            false_acceptance_pairs=sum(len(r['mistakes']['false_acceptance']) for r in subset),
                            false_rejection_pairs=sum(len(r['mistakes']['false_rejection']) for r in subset))
    out = HERE / 'multiplier-error-audit'; out.mkdir(exist_ok=True)
    result = dict(scope='Consumed static xxHash cases; cap sweep is sensitivity analysis, not independent observations or calibrated risk.',
                  source_sha256={p: sha256((HERE/p).read_bytes()).hexdigest() for p in sources},
                  implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  residual_parameters=model['residual'].get_params(), rows=rows, by_role=by_role,
                  fits=0, new_labels=0, cap_range_inclusive=[1,2048])
    with (out/'outcome.json').open('x') as f:
        json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps(by_role, indent=2))
    print(model['residual'].get_params())


if __name__ == '__main__':
    run()
