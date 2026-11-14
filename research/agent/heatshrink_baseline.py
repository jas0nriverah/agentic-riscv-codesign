"""Frozen13-circuit heatshrink baseline evaluation, one fit and one worker."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile,ZIP_DEFLATED
from comparator_coverage import ROOT,HERE,predict,blob,np,ExtraTreesRegressor,native
OUT=HERE/'heatshrink-baseline';WORK=ROOT/'generated/heatshrink-baseline'

def save(name,value):
    with (OUT/name).open('x') as f:json.dump(value,f,indent=2)
def read(name):return json.loads((OUT/name).read_text())

def prepare():
    raw=(HERE/'heatshrink-transfer/applicability.json').read_bytes();a=json.loads(raw)
    forms=a['selected']
    if len(forms)!=13 or len(set(forms))!=13:raise ValueError('Application sample changed')
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(train=[],test=forms,applicability_sha256=sha256(raw).hexdigest(),source_revision=a['source_revision'],elf_sha256=a['elf_sha256'],selection=a['selection'],budget=dict(fits=1,workers=1,new_labels=13),scope='Previously selected static decoder computations; target labels not yet measured. This evaluates baseline accuracy, not specialist gains or full application execution.'))

def freeze():
    plan=read('plan.json'); original=json.loads((ROOT/'results/feature-comparison/rows.json').read_text())
    full=json.loads((HERE/'full-packed/outcome.json').read_text()); cols=json.loads((ROOT/'results/feature-comparison/columns.json').read_text())
    idx=predict.runtime.mapping_indices()
    with np.load(ROOT/'results/feature-comparison/inputs.npz') as data:x=data['x'][:,[cols.index(c) for c in predict.runtime.mapping_columns()]]
    extra={}
    for source in json.loads(blob('research/agent/carry-baseline.json'))['sources']:
        path=source['path']; rows=json.loads(blob(path+'/candidates.json')); mx=predict.matrix(rows,json.loads(blob(path+'/features.json')))
        extra.update({r['formula']:v[idx] for r,v in zip(rows,mx)})
    base=predict.load('base'); extractor=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=base.frozen_tool)
    compare=json.loads((HERE/'carry-coverage/plan.json').read_text())['train']
    cx,_=extractor.matrix([dict(formula=f) for f in compare],workers=1);extra.update({f:v[idx] for f,v in zip(compare,cx)})
    targets=json.loads((HERE/'packed-baseline/outcome.json').read_text())['training']
    x=np.vstack([x,[extra[r['formula']] for r in targets]]); y=full['training_labels']+[r['packed_logic_cells'] for r in targets]
    fitforms={r['formula'] for r in original+targets}; assert len(fitforms)==len(y)==1937
    assert not fitforms&set(plan['train']+plan['test']) and not set(plan['train'])&set(plan['test'])
    models={'control':ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(x,y)}
    def predictions(forms):
        qx,_=extractor.matrix([dict(formula=f) for f in forms],workers=1)
        return {a:m.predict(qx[:,idx]).tolist() for a,m in models.items()}
    consumed={}
    for name,panel in json.loads((HERE/'packed-features.json').read_text())['panels'].items():
        p=predictions(panel['formulas']); assert np.array_equal(p['control'],panel['predictions']['selected'])
        consumed[name]=dict(formulas=panel['formulas'],labels=panel['labels'],predictions=p)
    for name in ('shift-expert-validation','shift-input-validation','jsmn-transfer'):
        folder=HERE/name;old=json.loads((folder/'packed-freeze.json').read_text());truth=json.loads((folder/'outcome.json').read_text())
        pred=predictions(old['formulas'])
        if pred['control']!=old['predictions']['control']:raise ValueError('Control replay mismatch')
        consumed[name]=dict(formulas=old['formulas'],labels=truth['packed_labels'],predictions=pred)
    save('consumed-replay.json',consumed)
    save('packed-freeze.json',dict(formulas=plan['test'],predictions=predictions(plan['test']),training_rows=dict(control=1937),parameters=predict.runtime.FIXED_PARAMETERS,source_sha256={p:sha256((OUT/p).read_bytes()).hexdigest() for p in ('plan.json',)}))


def measure():
    native.trial.OUT=OUT;native.trial.WORK=WORK
    raw=(OUT/'packed-freeze.json').read_bytes();f=json.loads(raw)
    for name,digest in f['source_sha256'].items():
        if sha256((OUT/name).read_bytes()).hexdigest()!=digest:raise ValueError('Freeze source changed')
    result=native.trial.measure('test',f['formulas'])
    binary=Path(shutil.which('nextpnr-ice40')).resolve()
    expected=json.loads((HERE/'qoi-packing/outcome.json').read_text())['binary_sha256']
    if sha256(binary.read_bytes()).hexdigest()!=expected:raise ValueError('Packing tool changed')
    labels=[]
    for i in range(len(f['formulas'])):
        folder=WORK/'test/labels'/str(i)
        cmd=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'ice40-netlist.json'),'--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        run=subprocess.run(cmd,capture_output=True,text=True,timeout=15);log=run.stdout+run.stderr
        (folder/'pack.log').write_text(log)
        if run.returncode:raise RuntimeError(log)
        cells=json.loads((folder/'packed.json').read_text())['modules']['top']['cells']
        count=sum(c['type']=='ICESTORM_LC' for c in cells.values())
        if count!=int(re.search(r'ICESTORM_LC:\s+(\d+)/',log).group(1)):raise ValueError('Netlist/log count mismatch')
        labels.append(count)
    pred=f['predictions']['control'];err=[abs(a-b) for a,b in zip(pred,labels,strict=True)]
    positive=[100*e/y for e,y in zip(err,labels) if y>0]
    metrics=dict(mae=sum(err)/len(err),worst_under=max(0,max(y-p for p,y in zip(pred,labels))),worst_over=max(0,max(p-y for p,y in zip(pred,labels))),mape_positive_targets=sum(positive)/len(positive) if positive else None,mape_target_count=len(positive),zero_target_count=sum(y==0 for y in labels),caps={c:dict(false_accept=sum(p<=c<y for p,y in zip(pred,labels)),false_reject=sum(y<=c<p for p,y in zip(pred,labels))) for c in (32,64,128)})
    with ZipFile(OUT/'packing-evidence.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((WORK/'test/labels').glob('*/*')):
            if p.name in ('packed.json','pack.log'):z.write(p,p.relative_to(WORK))
    save('outcome.json',dict(**result,packed_labels=labels,metrics=metrics,freeze_sha256=sha256(raw).hexdigest(),binary_sha256=expected))
    print(json.dumps(metrics,indent=2))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','test']);a=p.parse_args()
    {'prepare':prepare,'freeze':freeze,'test':measure}[a.stage]()
