"""Answer formula-area questions from a revision-pinned iCE40 evidence inventory."""
import argparse
import hashlib
import json
from functools import lru_cache

from predict_calibrated import PARAMETERS, TEMPLATES, predict
from retrieve import git

CUTOFF = '8bac1ec41dba86c0db7b27179b64b5ab64d96f02'


@lru_cache(maxsize=1)
def inventory():
    def contents(path):
        return git('show', f'{CUTOFF}:{path}')

    records = {}

    def add(formula, cost, role, path, pointer, identity=None):
        key = predict.parse_formula(formula).canonical()
        if key in records or type(cost) is not int or cost < 0:
            raise ValueError('Duplicate formula or invalid measured label')
        records[key] = dict(measured_lut4=cost, role=role, source=path,
                            json_pointer=pointer, formula_source=identity or path)

    path = 'results/arithmetic-stress/observations.json'
    for i, row in enumerate(json.loads(contents(path))['rows']):
        add(row['formula'], row['measured_lut4'], 'calibration', path, f'/rows/{i}/measured_lut4')
    for pilot in ('calibration-gate-pilot','frozen-weight-pilot','envelope-audit'):
        prefix = f'research/agent/{pilot}'
        freeze_path = f'{prefix}/freeze.json'
        freeze_text = contents(freeze_path)
        freeze = json.loads(freeze_text)
        path = f'{prefix}/outcome.json'
        outcome = json.loads(contents(path))
        if hashlib.sha256(freeze_text.encode()).hexdigest() != outcome['freeze_sha256']:
            raise ValueError(f'Freeze mismatch in {pilot}')
        if pilot == 'envelope-audit':
            for i, (r, original) in enumerate(zip(outcome['results'], freeze['missing'], strict=True)):
                if r['formula'] != original['formula']:
                    raise ValueError('Formula mismatch')
                add(r['formula'],r['measured'],pilot,path,f'/results/{i}/measured')
        else:
            for i,(formula,label) in enumerate(zip(freeze['formulas'],outcome['labels'],strict=True)):
                add(formula,label,pilot,path,f'/labels/{i}',freeze_path+f'#/formulas/{i}')
    expected = {pattern.format(value) for name,pattern in TEMPLATES.items()
                for value in PARAMETERS['multiply' if 'mul' in name else 'shift']}
    if set(records) != expected:
        raise ValueError('Evidence inventory differs from routed formula domain')
    return records


def answer(formula):
    key = predict.parse_formula(formula).canonical()
    row = inventory().get(key)
    if row is None:
        return dict(formula=key, revision=CUTOFF, status='outside_measured_inventory')
    return dict(formula=key, revision=CUTOFF, status='measured', target='isolated iCE40 LUT4', **row)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('formula')
    print(json.dumps(answer(parser.parse_args().formula), indent=2))
