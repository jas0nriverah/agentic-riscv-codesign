"""Pinned new application and prospective bounded measurement-policy comparison."""
from collections import Counter
from hashlib import sha256
import json
import random
import subprocess
import sys
from zipfile import ZipFile,ZIP_DEFLATED
import heatshrink_baseline as trial
from budget_priority import select
from diverse_budget_priority import choose
REVISION='23856752fbd139da0b8ca6e471a13d5bcc99a08d'
trial.OUT=trial.HERE/'aes-baseline';trial.WORK=trial.ROOT/'generated/aes-baseline'
PREFIX=str(trial.ROOT.parent/'toolchains/xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-')

def prepare():
    from shift_coverage import normalized
    sys.path.insert(0,str(trial.ROOT/'src'))
    from candidates import readProgram,extractCandidates
    checkout=trial.ROOT/'generated/tiny-aes-source'
    if subprocess.check_output(['git','-C',str(checkout),'rev-parse','HEAD'],text=True).strip()!=REVISION:raise ValueError('Source revision mismatch')
    for name in ('aes.c','aes.h','unlicense.txt'):
        if (trial.OUT/name).read_bytes()!=(checkout/name).read_bytes():raise ValueError('Source bytes differ')
    trial.WORK.mkdir(parents=True,exist_ok=True);elf=trial.WORK/'aes.elf'
    flags=['-march=rv32im','-mabi=ilp32','-O2','-ffreestanding','-fno-builtin','-DAES128=1','-DCBC=1','-DECB=1','-DCTR=1',str(trial.OUT/'aes.c'),'-nostdlib','-Wl,-e,AES_ECB_encrypt','-Wl,--defsym,memcpy=0x200000','-o',str(elf)]
    subprocess.run([PREFIX+'gcc',*flags],check=True,timeout=30)
    program=readProgram(elf,PREFIX+'objdump');pool={}
    for symbol in sorted({r['symbol'] for r in program.values()}):
        body={pc:r for pc,r in program.items() if r['symbol']==symbol}
        for row in extractCandidates(body,Counter({pc:1 for pc in body}),{min(body)},4):pool.setdefault(row['formula'],set()).add(symbol)
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        if trial.OUT in p.parents:continue
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    novel=sorted([f for f in pool if normalized(f) not in history],key=lambda f:sha256(f.encode()).hexdigest());sample=novel[:16]
    if len(sample)<4:raise ValueError('Too few novel circuits for declared policy budget')
    trial.save('plan.json',dict(train=[],test=sample,pool=[dict(formula=f,functions=sorted(pool[f])) for f in sorted(pool)],pool_count=len(pool),novel_count=len(novel),source_revision=REVISION,source_sha256={n:sha256((trial.OUT/n).read_bytes()).hexdigest() for n in ('aes.c','aes.h','unlicense.txt')},compiler=subprocess.check_output([PREFIX+'gcc','-dumpfullversion'],text=True).strip(),flags=flags,elf_sha256=sha256(elf.read_bytes()).hexdigest(),history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),selection='First up to16 normalized-new formulas by SHA256, before predictions and labels',budget=dict(fits=1,workers=1,labels=len(sample),policy_measurements=4),random_seed=20261114,policy_hashes={n:sha256((trial.HERE/n).read_bytes()).hexdigest() for n in ('budget_priority.py','diverse_budget_priority.py')},scope='Static AES128 RV32IM/O2 computation sample; ELF only disassembled, never executed; memcpy has dummy address. No cryptographic correctness, runtime frequency, CPU timing or speedup claim.'))
    with ZipFile(trial.OUT/'build-evidence.zip','x',ZIP_DEFLATED) as z:z.write(elf,'aes.elf')
    print('Pool',len(pool),'novel',len(novel),'selected',len(sample))

def freeze():
    trial.freeze();f=trial.read('packed-freeze.json');p=trial.read('plan.json')
    for name,digest in p['policy_hashes'].items():
        if sha256((trial.HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Policy changed')
    candidates=[dict(formula=form,prediction=pred) for form,pred in zip(f['formulas'],f['predictions']['control'],strict=True)]
    boundary=select(candidates,4);diverse=choose(candidates,4)
    random_forms=random.Random(p['random_seed']).sample(sorted(f['formulas']),4)
    trial.save('policy-freeze.json',dict(prediction_sha256=sha256((trial.OUT/'packed-freeze.json').read_bytes()).hexdigest(),boundary=[r['formula'] for r in boundary],diverse=[r['formula'] for r in diverse['selected']],diversity_underfilled=diverse['underfilled'],random=random_forms,seed=p['random_seed'],scope='Selections fixed before labels; all sample labels collected to score missed errors as well as selected errors'))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','test']);a=p.parse_args()
    {'prepare':prepare,'freeze':freeze,'test':trial.measure}[a.stage]()
