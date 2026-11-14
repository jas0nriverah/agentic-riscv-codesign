"""Development-only regime features; thresholds are hypotheses, not cost laws."""
import json
from hashlib import sha256
from pathlib import Path
import numpy as np
from reverse_sub_bit_model import features as previous_features

HERE = Path(__file__).resolve().parent
COLUMNS = ['direct', 'left_shift1', 'xor_input', 'right_shift3',
           'trailing_ones', 'left_even', 'short_carry_nonright', 'short_carry_right']


def features(formula):
    row = previous_features(formula)
    if row is None:
        return None
    group = row[:4].index(1.0)
    ones = row[4]
    width = [32, 31, 32, 29][group]
    # The threshold is an explicit extrapolation hypothesis. Boundary cases
    # have not been independently measured; do not interpret as proven mapping.
    short = ones >= width - 2
    return row + [float(group == 1 and ones == 0),
                  float(group != 3 and short), float(group == 3 and short)]


def fit(rows):
    selected = [(features(r['formula']), r['packed_logic_cells']) for r in rows]
    selected = [(x, y) for x, y in selected if x is not None]
    x = np.asarray([x for x, _ in selected]); y = np.asarray([y for _, y in selected])
    coef, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank != len(COLUMNS):
        raise ValueError('Regime coefficients not identified')
    return dict(columns=COLUMNS, coefficients=coef.tolist(), rank=int(rank),
                training_count=len(y), training_mae=float(np.mean(abs(x @ coef-y))))


def predict_one(formula, model, fallback):
    row = features(formula)
    return fallback if row is None else float(max(0, np.rint(np.dot(row, model['coefficients']))))


def main():
    paths = [HERE/'reverse-sub-coverage/training.json',
             HERE/'reverse-bit-validation/packed-freeze.json',
             HERE/'reverse-bit-validation/outcome.json']
    training = json.loads(paths[0].read_text())['training']
    freeze = json.loads(paths[1].read_text()); outcome = json.loads(paths[2].read_text())
    training += [dict(formula=f, packed_logic_cells=y) for f, y in
                 zip(freeze['formulas'], outcome['packed_labels'], strict=True)]
    model = fit(training)
    from comparator_router_replay import metrics
    replays = {}
    for name in ['reverse-sub-coverage', 'reverse-bit-validation']:
        folder = HERE/name
        f = json.loads((folder/'packed-freeze.json').read_text())
        o = json.loads((folder/'outcome.json').read_text())
        p = [predict_one(form, model, fallback) for form, fallback in
             zip(f['formulas'], f['predictions']['coverage'], strict=True)]
        replays[name] = dict(predictions=p, metrics=metrics(p, o['packed_labels'], True))
    print(json.dumps(dict(scope='Consumed development fit and replay only; no independent gain or promotion.',
                          model=model, source_sha256={str(p.relative_to(HERE)):sha256(p.read_bytes()).hexdigest() for p in paths},
                          implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), replays=replays), indent=2))


if __name__ == '__main__':
    main()
