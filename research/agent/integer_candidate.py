"""One predeclared cap-preserving integer estimator on historical predictions."""
import json
import math
from collections import defaultdict
from statistics import mean
from check_width_transfer import read

CAPS = (32, 64, 128)


def estimate(base):
    rounded = math.floor(base + 0.5)
    for cap in CAPS:
        if base > cap:
            rounded = max(cap + 1, rounded)
    return rounded


def evaluate(rows, application=None):
    estimates = [estimate(base) for _,base,_ in rows]
    summaries = {}
    for key, points in [('base', [r[1] for r in rows]), ('integer', estimates)]:
        groups = defaultdict(list)
        errors, relative, under = [], [], []
        budgets = {cap: [0,0] for cap in CAPS}
        for (actual, base, group), point in zip(rows, points):
            error = abs(point-actual)
            errors.append(error)
            groups[group].append(error)
            if actual > 0:
                relative.append(100*error/actual)
            under.append(actual-point)
            for cap in CAPS:
                assert (point<=cap)==(base<=cap)
                budgets[cap][0] += point<=cap<actual
                budgets[cap][1] += actual<=cap<point
        primary = mean(map(mean, groups.values()))
        if application:
            families = defaultdict(list)
            for outcome in application['outcomes']:
                if outcome['status'] != 'empty':
                    families[outcome['family']].append(mean(
                        e for e,r in zip(errors,application['rows']) if outcome['program'] in r['programs']))
            primary = mean(map(mean, families.values()))
        summaries[key] = dict(primary_mae=primary, pooled_mae=mean(errors), positive_mape=mean(relative),
                              worst_underprediction=max(0,max(under)), budgets_FA_FR=budgets)
    return dict(count=len(rows), changed=sum(p!=r[1] for p,r in zip(estimates,rows)), **summaries)


def main():
    dev = read('results/feature-comparison/predictions.json')
    panels = {'development':evaluate([(r['actual_lut4'],r['predicted_lut4']['mapping217'],r['group']) for r in dev])}
    for panel in ('research-baselines','application-transfer','arithmetic-stress'):
        data = read(f'results/{panel}/observations.json')
        panels[panel] = evaluate([(r['measured_lut4'],r['predictions']['base'],r.get('group','all'))
                                  for r in data['rows']],data if 'outcomes' in data else None)
    return panels


if __name__ == '__main__':
    print(json.dumps(main(),indent=2))
