"""Enumerate the research predictor's finite routing domain and check missing labels."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from calibration_gate import ROOT, read, verify_rtl_batch, run_synthesis
from predict_calibrated import PARAMETERS, TEMPLATES, predict, route

HERE = Path(__file__).resolve().parent
OUT = HERE/'envelope-audit'
WORK = ROOT/'generated/envelope-audit'


def write(name, obj):
    OUT.mkdir(exist_ok=True)
    with (OUT/name).open('x') as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write('\n')


def freeze():
    existing = {r['formula']:'calibration' for r in read('results/arithmetic-stress/observations.json')['rows']}
    for pilot in ('calibration-gate-pilot','frozen-weight-pilot'):
        source = (HERE/pilot/'freeze.json').read_bytes()
        outcome = json.loads((HERE/pilot/'outcome.json').read_text())
        assert hashlib.sha256(source).hexdigest() == outcome['freeze_sha256']
        formulas = json.loads(source)['formulas']
        assert len(formulas)==len(outcome['labels'])
        existing.update(dict.fromkeys(formulas,pilot))
    domain = {pattern.format(value): name for name,pattern in TEMPLATES.items()
              for value in PARAMETERS['multiply' if 'mul' in name else 'shift']}
    assert set(existing)<=set(domain)
    rows=[dict(formula=f) for f in domain if f not in existing]
    model=predict.load('base')
    x,_=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=model.frozen_tool).matrix(rows,workers=1)
    points=model.predict_features(rows,x)
    predictions=[]
    for row,point in zip(rows,points,strict=True):
        b=point['predicted_lut4']
        result=route(row['formula'],b)
        assert result['template']==domain[row['formula']]
        predictions.append(dict(**row, base=b, **result))
    write('freeze.json',dict(domain_count=len(domain),existing=dict(Counter(existing.values())),missing=predictions))


def measure():
    source=(OUT/'freeze.json').read_bytes()
    rows=json.loads(source)['missing']
    proof=verify_rtl_batch([r['formula'] for r in rows],WORK/'proof',seed=20261117,random_vectors=256,timeout=30)
    assert proof['verified']
    results=[]
    for i,row in enumerate(rows):
        folder=WORK/'labels'/str(i)
        metrics=run_synthesis(row['formula'],folder,timeout=15)
        cells=json.loads((folder/'ice40-netlist.json').read_text())['modules']['candidate']['cells']
        actual=Counter(c['type'] for c in cells.values())['SB_LUT4']
        assert actual==metrics['ice40_lut4_count']
        results.append(dict(**row, measured=actual))
    with ZipFile(OUT/'evidence.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((WORK/'labels').glob('*/*'))+sorted((WORK/'proof').iterdir()):
            if p.is_file(): z.write(p,p.relative_to(WORK))
    write('outcome.json',dict(freeze_sha256=hashlib.sha256(source).hexdigest(), results=results,
                               evidence_sha256=hashlib.sha256((OUT/'evidence.zip').read_bytes()).hexdigest(),
                               rtl_checks=proof['total_comparisons']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    freeze() if parser.parse_args().stage=='freeze' else measure()
