"""Pinned new-application static candidate test; no application execution/speedup claim."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import subprocess
import sys
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
import acquisition_comparison as trial
from budget_disagreement import decision
trial.OUT=trial.HERE/'jsmn-transfer';trial.WORK=trial.ROOT/'generated/jsmn-transfer'
trial.native.trial.OUT=trial.OUT;trial.native.trial.WORK=trial.WORK
REVISION='25647e692c7906b96ffd2b05ca54c097948e879c'
PREFIX=str(trial.ROOT.parent/'toolchains/xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-')

def prepare():
    sys.path.insert(0,str(trial.ROOT/'src'))
    from candidates import readProgram,extractCandidates
    trial.WORK.mkdir(parents=True,exist_ok=True)
    source=trial.OUT/'jsmn.h';elf=trial.WORK/'jsmn.elf'
    flags=['-march=rv32im','-mabi=ilp32','-O2','-ffreestanding','-fno-builtin','-x','c',str(source),'-nostdlib','-Wl,-e,jsmn_parse','-o',str(elf)]
    subprocess.run([PREFIX+'gcc',*flags],check=True)
    program=readProgram(elf,PREFIX+'objdump');pool={}
    symbols=sorted({r['symbol'] for r in program.values() if r['symbol'].startswith('jsmn_')})
    for function in symbols:
        body={pc:r for pc,r in program.items() if r['symbol']==function}
        for r in extractCandidates(body,Counter({pc:1 for pc in body}),{min(body)},4):pool.setdefault(r['formula'],[]).append(function)
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(trial.predict.parse_formula(v).canonical())
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    novel=sorted(set(pool)-history,key=lambda f:sha256(f.encode()).hexdigest());test=novel[:16]
    if not test:raise ValueError('No exact-new application formulas')
    sourceplan=json.loads((trial.HERE/'acquisition-comparison/plan.json').read_text())
    trial.save('plan.json',dict(**{k:sourceplan[k] for k in ('train','acquired','active','random')},test=test,functions=[pool[f] for f in test],pool_size=len(pool),novel_pool_size=len(novel),selection='First at most16 exact-new formulas by SHA256; no labels or predictions used',source_revision=REVISION,source_sha256=sha256(source.read_bytes()).hexdigest(),compiler=subprocess.check_output([PREFIX+'gcc','-dumpfullversion'],text=True).strip(),flags=flags,elf_sha256=sha256(elf.read_bytes()).hexdigest(),history_size=len(history),fits=4,workers=1,scope='Static JSON-parser computations; uniform synthetic visits, application never executed, not dynamic hotness or speedup',gate='Report every candidate against original and coverage controls; no application-accuracy or budget regression allowed for promotion'))
    for name in ('train.json','acquired.json'):
        with (trial.OUT/name).open('xb') as f:f.write((trial.HERE/'acquisition-comparison'/name).read_bytes())

def freeze():
    trial.freeze()
    f=trial.read('packed-freeze.json')
    previous=json.loads((trial.HERE/'acquisition-comparison/consumed-replay.json').read_text())
    assert trial.read('consumed-replay.json')==previous
    trial.save('policy-freeze.json',dict(prediction_sha256=sha256((trial.OUT/'packed-freeze.json').read_bytes()).hexdigest(),decisions={arm:[decision(a,b) for a,b in zip(f['predictions']['coverage'],f['predictions'][arm])] for arm in ('active','random')},scope='Measurement deferral fixed before labels; shared errors remain possible'))

def measure():
    raw=(trial.OUT/'packed-freeze.json').read_bytes(); f=json.loads(raw)
    result=trial.native.trial.measure('test',f['formulas']); binary=Path(shutil.which('nextpnr-ice40')).resolve()
    assert sha256(binary.read_bytes()).hexdigest()==json.loads((trial.HERE/'qoi-packing/outcome.json').read_text())['binary_sha256']
    packed=[]
    for i in range(16):
        folder=trial.WORK/'test/labels'/str(i)
        cmd=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'ice40-netlist.json'),'--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=15); (folder/'pack.log').write_text(r.stdout+r.stderr); assert r.returncode==0
        net=json.loads((folder/'packed.json').read_text()); packed.append(Counter(c['type'] for c in net['modules']['top']['cells'].values())['ICESTORM_LC'])
    y=np.array(packed); metrics={}
    for arm,seq in f['predictions'].items():
        p=np.array(seq); e=abs(p-y)
        metrics[arm]=dict(mae=float(e.mean()),worst_under=float(max(0,max(y-p))),worst_over=float(max(0,max(p-y))),caps={c:dict(false_accept=int(sum((p<=c)&(y>c))),false_reject=int(sum((p>c)&(y<=c)))) for c in (32,64,128)})
    with ZipFile(trial.OUT/'packing-evidence.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((trial.WORK/'test/labels').glob('*/*')):
            if p.name in ('packed.json','pack.log'): z.write(p,p.relative_to(trial.WORK))
    trial.save('outcome.json',dict(**result,packed_labels=packed,metrics=metrics,freeze_sha256=sha256(raw).hexdigest()))
    print(json.dumps(metrics,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','freeze','test']);s=p.parse_args().stage
    {'prepare':prepare,'freeze':freeze,'test':measure}[s]()
