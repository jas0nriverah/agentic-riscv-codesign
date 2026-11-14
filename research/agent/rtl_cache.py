"""Measure exact generated-RTL reuse with a fold-local training-only label cache."""
import hashlib
import json
from collections import defaultdict

from check_width_transfer import read
from isaforge.rtl import generate_rtl
from retrieve import REVISION


def key(formula):
    return hashlib.sha256(generate_rtl(formula).encode()).hexdigest()


def compare(training, queries):
    labels = defaultdict(set)
    formulas = defaultdict(set)
    for formula, actual in training:
        identity = key(formula)
        labels[identity].add(actual)
        formulas[identity].add(formula)
    rows = []
    for formula, base, actual in queries:
        identity = key(formula)
        costs = labels.get(identity, set())
        prediction = next(iter(costs)) if len(costs) == 1 else base
        rows.append(dict(formula=formula, rtl_sha256=identity, hit=len(costs)==1,
                         ambiguous=len(costs)>1, same_formula=formula in formulas.get(identity, ()),
                         actual=actual, base=base, prediction=prediction))
    return rows


def summarize(rows):
    hits = [r for r in rows if r['hit']]
    def mae(field):
        return sum(abs(r[field]-r['actual']) for r in rows)/len(rows)
    return dict(rows=len(rows), hits=len(hits), ambiguous=sum(r['ambiguous'] for r in rows),
                same_formula_hits=sum(r['same_formula'] for r in hits),
                inconsistent_hits=sum(r['actual']!=r['prediction'] for r in hits),
                changed=sum(r['base']!=r['prediction'] for r in hits),
                pooled_mae_base=mae('base'), pooled_mae_with_cache=mae('prediction'),
                hit_rows=hits)


def main():
    points = read('results/feature-comparison/predictions.json')
    def training(rows):
        return [(r['formula'],r['actual_lut4']) for r in rows]
    heldout = []
    for fold in sorted({r['validation_fold'] for r in points}):
        train = [r for r in points if r['validation_fold'] != fold]
        test = [r for r in points if r['validation_fold'] == fold]
        assert not {r['group'] for r in train} & {r['group'] for r in test}
        heldout.extend(compare(training(train), [(r['formula'],r['predicted_lut4']['mapping217'],r['actual_lut4']) for r in test]))
    panels = {'development':summarize(heldout)}
    for panel in ('research-baselines','application-transfer','arithmetic-stress'):
        observations = read(f'results/{panel}/observations.json')['rows']
        panels[panel] = summarize(compare(training(points), [(r['formula'],r['predictions']['base'],r['measured_lut4'])
                                                               for r in observations]))
    return dict(revision=REVISION, training_rows=len(points), panels=panels)


if __name__ == '__main__':
    print(json.dumps(main(),indent=2))
