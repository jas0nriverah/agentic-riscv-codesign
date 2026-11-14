"""Bounded nested-comparator training coverage; reserve validation before labels."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED
import shift_coverage as base
from shift_expert import applies

OUT=base.HERE/'comparator-coverage'
WORK=base.ROOT/'generated/comparator-coverage'

def prepare():
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(base.normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((base.ROOT/'results').rglob('*.json'))+sorted(base.HERE.rglob('*.json')):
        if OUT in p.parents:continue
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['or(in0,sltiu(sltiu(addi(in1,{}),2),1))',
              'xor(in0,sltiu(sltiu(addi(in1,{}),2),1))',
              'or(in1,sltiu(sltiu(addi(in0,{}),3),1))',
              'and(in0,sltiu(sltiu(addi(in1,{}),3),1))']
    train=[];test=[]
    for pattern in patterns:
        choices=[pattern.format(k) for k in range(3073,3137) if base.normalized(pattern.format(k)) not in history]
        if len(choices)<8:raise ValueError('Insufficient fresh formulas')
        # Selection fixed by hash, never by predicted performance or labels.
        choices=sorted(choices,key=lambda f:sha256(f.encode()).hexdigest())[:8]
        train.extend(choices[:4]);test.extend(choices[4:])
    if len(set(train+test))!=32:raise ValueError('Duplicate formulas')
    OUT.mkdir(exist_ok=True)
    diagnosis=[]
    folder=base.HERE/'shift-expert-validation'
    f=json.loads((folder/'packed-freeze.json').read_text());o=json.loads((folder/'outcome.json').read_text())
    for form,y,p in zip(f['formulas'],o['packed_labels'],f['predictions']['routed'],strict=True):
        if p<=64<y:diagnosis.append(dict(formula=form,measured=y,predicted=p,expert_applies=applies(form)))
    report=dict(train=train,test=test,patterns=patterns,diagnosis=diagnosis,
        source_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=base.ROOT,text=True).strip(),
        source_sha256={n:sha256((folder/n).read_bytes()).hexdigest() for n in ('packed-freeze.json','outcome.json')},
        compute=dict(fits=2,training_synthesis=16,validation_synthesis=16,workers=1,trees=300),
        models='Control1937 vs augmented1953, fixed217 features and ExtraTrees parameters; preserve shift expert as separate candidate',
        selection='Four prescribed structures, first8 unseen constants per structure by SHA256; first4 training, last4 reserved',
        gate='Require pooled and each subgroup MAE and all cap32/64/128 false accept/reject counts no worse; replay consumed panels and retain regressions. Freeze predictions before validation measurements.',
        scope='Related synthetic template validation, not independent application or risk certification. No margin tuning on consumed false acceptances.',
        literature='https://arxiv.org/abs/2208.02814: risk control is a separate calibrated procedure; this coverage experiment does not establish such a guarantee.')
    with (OUT/'plan.json').open('x') as s:json.dump(report,s,indent=2)
    print('Reserved16 training and16 validation circuits before any new labels')

def measure_training():
    base.native.trial.OUT=OUT;base.native.trial.WORK=WORK
    plan=json.loads((OUT/'plan.json').read_text())
    result=base.native.trial.measure('train',plan['train'])
    binary=Path(shutil.which('nextpnr-ice40')).resolve()
    expected=json.loads((base.HERE/'qoi-packing/outcome.json').read_text())['binary_sha256']
    if sha256(binary.read_bytes()).hexdigest()!=expected:raise ValueError('Packing binary changed')
    labels=[]
    for i,formula in enumerate(plan['train']):
        folder=WORK/'train/labels'/str(i)
        cmd=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'ice40-netlist.json'),'--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=15)
        (folder/'pack.log').write_text(r.stdout+r.stderr)
        if r.returncode:raise RuntimeError(r.stderr)
        net=json.loads((folder/'packed.json').read_text())
        labels.append(dict(formula=formula,packed_logic_cells=Counter(c['type'] for c in net['modules']['top']['cells'].values())['ICESTORM_LC']))
    with ZipFile(OUT/'training-packed-evidence.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((WORK/'train/labels').glob('*/*')):
            if p.name in ('packed.json','pack.log'):z.write(p,p.relative_to(WORK))
    with (OUT/'training.json').open('x') as s:json.dump(dict(**result,training=labels,plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),binary_sha256=expected),s,indent=2)
    print(json.dumps(labels,indent=2))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','train']);args=p.parse_args()
    {'prepare':prepare,'train':measure_training}[args.stage]()
