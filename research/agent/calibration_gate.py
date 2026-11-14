"""Prospective transfer of a split-stability gate on four arithmetic templates."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median
from time import monotonic
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from prospective_queue import ROOT, CAPS, predict, verify_rtl_batch, run_synthesis
from check_width_transfer import read
from residual_support import correct

OUT = Path(__file__).resolve().parent/'calibration-gate-pilot'
WORK = ROOT/'generated/calibration-gate-pilot'
TEMPLATES = {
    'xor_then_constmul':'mul(xor(in0,in1),addi(0,{}))',
    'constmul_then_xor':'xor(mul(in0,addi(0,{})),in1)',
    'xor_signed_shift':'sub(srai(xor(in0,in1),{}),srai(in1,31))',
    'and_signed_shift':'sub(srai(and(in0,in1),{}),srai(in1,31))',
}


def save(name,obj):
    OUT.mkdir(exist_ok=True)
    with (OUT/name).open('x') as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write('\n')


def freeze():
    history=set(read('results/control-sharing-coverage-data/historical-formulas.json'))
    for panel in ('queue-pilot','template-pilot'):
        history.update(json.loads((OUT.parent/panel/'freeze.json').read_text())['formulas'])
    for path in ('control-sharing-coverage-data/candidates','control-sharing-coverage-validation/pool-candidates',
                 'feature-comparison/rows','arithmetic-stress/candidates','research-baselines/candidates','application-transfer/candidates'):
        history.update(r['formula'] for r in read('results/'+path+'.json'))
    rows=read('results/arithmetic-stress/observations.json')['rows']
    formulas, names, rules=[],[],{}
    for name,pattern in TEMPLATES.items():
        prior=[r for r in rows if r['group']==name]
        residual=[r['measured_lut4']-r['predictions']['base'] for r in prior]
        assert len(residual)==8
        gap=abs(median(residual[::2])-median(residual[1::2]))
        rules[name]=dict(offset=median(residual),gap=gap,active=gap<=4,ids=[r['id'] for r in prior])
        # Select four exact-new values in ascending order from a fixed range.
        values=range(175,1024,16) if 'mul' in name else range(1,31,2)
        choices=[pattern.format(v) for v in values if pattern.format(v) not in history][:4]
        if len(choices)!=4: raise ValueError(f'Insufficient exact-new inputs for {name}')
        formulas.extend(choices)
        names.extend([name]*4)
    model=predict.load('base')
    inputs=[dict(formula=f) for f in formulas]
    x,_=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=model.frozen_tool).matrix(inputs,workers=1)
    base=[r['predicted_lut4'] for r in model.predict_features(inputs,x)]
    adjusted=[correct(b,rules[n]['offset']) for b,n in zip(base,names)]
    gated=[a if rules[n]['active'] else b for a,b,n in zip(adjusted,base,names)]
    save('freeze.json',dict(formulas=formulas,templates=names,rules=rules,base=base,adjusted=adjusted,gated=gated,
                            history_size=len(history),tool=model.frozen_tool))


def measure(out=None, work=None, estimators=('base','adjusted','gated'), seed=20261115):
    out = OUT if out is None else out
    work = WORK if work is None else work
    raw=(out/'freeze.json').read_bytes()
    d=json.loads(raw)
    start=monotonic()
    proof=verify_rtl_batch(d['formulas'],work/'proof',random_vectors=256,seed=seed,timeout=30)
    assert proof['verified']
    labels=[]
    for i,formula in enumerate(d['formulas']):
        folder=work/'labels'/str(i)
        result=run_synthesis(formula,folder,timeout=15)
        cells=json.loads((folder/'ice40-netlist.json').read_text())['modules']['candidate']['cells']
        count=Counter(c['type'] for c in cells.values())['SB_LUT4']
        assert count==result['ice40_lut4_count']
        labels.append(count)
    y=np.asarray(labels)
    scores={}
    for name in estimators:
        p=np.asarray(d[name])
        for cap in CAPS: assert np.array_equal(p<=cap,np.asarray(d['base'])<=cap)
        err=abs(y-p)
        scores[name]=dict(mae=float(err.mean()),positive_mape=float(100*(err[y>0]/y[y>0]).mean()),
                          template_mae=err.reshape(4,4).mean(axis=1).tolist(),
                          worst_under=float(max(0,np.max(y-p))),
                          false_accept=((p[:,None]<=CAPS)&(y[:,None]>CAPS)).sum(axis=0).tolist(),
                          false_reject=((p[:,None]>CAPS)&(y[:,None]<=CAPS)).sum(axis=0).tolist())
    with ZipFile(out/'evidence.zip','x',ZIP_DEFLATED) as archive:
        for path in sorted((work/'labels').glob('*/*'))+sorted((work/'proof').iterdir()):
            if path.is_file(): archive.write(path,path.relative_to(work))
    outcome=dict(labels=labels,metrics=scores,rtl_checks=proof['total_comparisons'],
         elapsed_measurement_seconds=monotonic()-start,freeze_sha256=hashlib.sha256(raw).hexdigest(),
         evidence_sha256=hashlib.sha256((out/'evidence.zip').read_bytes()).hexdigest())
    with (out/'outcome.json').open('x') as stream:
        json.dump(outcome,stream,indent=2,allow_nan=False)
        stream.write('\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    freeze() if parser.parse_args().stage=='freeze' else measure()
