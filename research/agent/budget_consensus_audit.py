"""Consumed-panel diagnostic: disagreement is not calibrated uncertainty."""
import json
import math
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAPS = (32, 64, 80, 81, 84, 89, 95, 128)


def select(predictions, cap, budget=4, policy='disagreement'):
    """Rank row indices without access to measured labels; None means unsupported."""
    if type(cap) is not int or cap <= 0 or type(budget) is not int or budget < 0:
        raise ValueError('Invalid cap or measurement budget')
    if policy not in ('disagreement', 'boundary'):
        raise ValueError('Unknown policy')
    ranked = []
    for i, row in enumerate(predictions):
        if not row or any(p is not None and (not math.isfinite(p) or p < 0) for p in row):
            raise ValueError('Invalid committee predictions')
        supported = all(p is not None for p in row)
        disagree = supported and min(row) <= cap < max(row)
        proximity = min(abs(p-cap) for p in row if p is not None) if any(p is not None for p in row) else float('inf')
        key = (not supported, proximity, i) if policy == 'boundary' else (not supported, not disagree, proximity, i)
        ranked.append((key, i))
    return [i for _, i in sorted(ranked)[:budget]]


def evaluate(rows, labels, cap, selected, consensus):
    counts = dict(measured=0, automated=0, unresolved=0, false_accept=0, false_reject=0, wrong_unanimous=0)
    for i, (row, label) in enumerate(zip(rows, labels, strict=True)):
        supported = all(p is not None for p in row)
        unanimous = supported and (max(row) <= cap or min(row) > cap)
        if unanimous and (row[-1] <= cap) != (label <= cap):
            counts['wrong_unanimous'] += 1
        if i in selected:
            counts['measured'] += 1
            continue
        if row[-1] is None or (consensus and not unanimous):
            counts['unresolved'] += 1
            continue
        counts['automated'] += 1
        counts['false_accept'] += int(row[-1] <= cap < label)
        counts['false_reject'] += int(label <= cap < row[-1])
    return counts


def run():
    source = HERE/'residual-resolution/outcome.json'
    saved = json.loads(source.read_text())
    hashes = {str(source.relative_to(HERE)): sha256(source.read_bytes()).hexdigest()}
    results = {}
    for panel, result in saved['results'].items():
        path = HERE/panel/'outcome.json'
        labels = json.loads(path.read_text())['packed_labels']
        hashes[str(path.relative_to(HERE))] = sha256(path.read_bytes()).hexdigest()
        arms = ('reference', 'semantic_reference', 'coverage_reference', 'candidate')
        rows = [[result['responses'][arm][i]['predicted_cells'] for arm in arms] for i in range(len(labels))]
        results[panel] = {}
        for cap in CAPS:
            policies = {'point': ([], False)}
            for policy in ('disagreement', 'boundary'):
                selected = select(rows, cap, policy=policy)
                policies[policy+'_point'] = (selected, False)
                policies[policy+'_consensus'] = (selected, True)
            results[panel][cap] = {name: dict(selected=selected, **evaluate(rows, labels, cap, selected, consensus)) for name, (selected, consensus) in policies.items()}
    out = HERE/'budget-consensus-audit'
    out.mkdir(exist_ok=True)
    artifact = dict(scope='Post-hoc consumed-panel diagnostic; extra caps selected from earlier observed errors. No independent validation or calibrated uncertainty claim.', fits=0, new_labels=0, measurement_budget_per_panel_cap=4, source_sha256=hashes, implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), results=results)
    with (out/'outcome.json').open('x') as f:
        json.dump(artifact, f, indent=2)
        f.write('\n')
    for policy in next(iter(next(iter(results.values())).values())):
        totals = {k: sum(r[policy][k] for p in results.values() for r in p.values()) for k in ('measured','automated','unresolved','false_accept','false_reject','wrong_unanimous')}
        print(policy, totals)

if __name__ == '__main__':
    run()
