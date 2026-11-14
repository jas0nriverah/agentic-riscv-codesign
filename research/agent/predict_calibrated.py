"""Experimental predictor for four parameterized templates on iCE40."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import re

from calibration_gate import TEMPLATES, correct, predict
from frozen_weight_trial import artifact, PARENT

# Observed arithmetic parameter sequences, spanning calibration and both pilots.
# The envelope audit reconciles every supported canonical formula to a measured label.
PARAMETERS = {'multiply': range(31, 288, 16), 'shift': range(1, 17)}


@lru_cache(maxsize=1)
def settings():
    weights = artifact('constrained-calibration.json')['rules']
    offsets = artifact('calibration-gate-pilot/freeze.json')['rules']
    return {name: (offsets[name]['offset'], weights[name]['weight']) for name in TEMPLATES}


def route(formula, base):
    canonical = predict.parse_formula(formula).canonical()
    for name, template in TEMPLATES.items():
        pattern = re.escape(template).replace(re.escape('{}'), r'([0-9]+)')
        match = re.fullmatch(pattern, canonical)
        if not match:
            continue
        parameter = int(match.group(1))
        family = 'multiply' if 'mul' in name else 'shift'
        if parameter not in PARAMETERS[family]:
            continue
        offset, weight = settings()[name]
        full = correct(base, offset)
        point = base + weight*(full-base)
        return dict(template=name, parameter=parameter, weight=weight, predicted_lut4=point)
    return dict(template=None, parameter=None, weight=0., predicted_lut4=base)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidates', required=True, type=Path)
    parser.add_argument('--features', type=Path, required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    rows = json.loads(args.candidates.read_text())
    x = predict.matrix(rows, json.loads(args.features.read_text()))
    points, _ = predict.predict(rows, x, 'base')
    estimates = []
    for row, point in zip(rows, points, strict=True):
        base = point['predicted_lut4']
        estimates.append(dict(formula=row['formula'], candidate_id=row.get('candidate_id'),
                              base_lut4=base, **route(row['formula'], base)))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as f:
        json.dump(dict(rule_revision=PARENT, calibration_status='uncalibrated',
                       predictions=estimates), f, indent=2, allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    main()
