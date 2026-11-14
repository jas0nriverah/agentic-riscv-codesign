"""Pinned xxHash32 application candidate inventory, before model predictions."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile,ZIP_DEFLATED

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
OUT=HERE/'xxhash-application';WORK=ROOT/'generated/xxhash-application'
REVISION='e626a72bc2321cd320e953a0ccf1584cad60f363'
PREFIX=str(ROOT.parent/'toolchains/xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-')

def main():
    from shift_coverage import normalized
    sys.path.insert(0,str(ROOT/'src'))
    from candidates import readProgram,extractCandidates
    checkout=ROOT/'generated/xxhash-source'
    if subprocess.check_output(['git','-C',str(checkout),'rev-parse','HEAD'],text=True).strip()!=REVISION:raise ValueError('Source changed')
    for name in ['xxhash.h','LICENSE']:
        if (OUT/name).read_bytes()!=(checkout/name).read_bytes():raise ValueError('Vendored source changed')
    WORK.mkdir(parents=True,exist_ok=True);elf=WORK/'xxhash.elf'
    flags=['-march=rv32im','-mabi=ilp32','-O2','-ffreestanding','-fno-builtin',str(OUT/'wrapper.c'),'-nostdlib','-Wl,-e,isaforge_hash','-Wl,--defsym,memcpy=0x200000','-o',str(elf)]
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
            for item in v:collect(item)
        elif isinstance(v,dict):
            for item in v.values():collect(item)
    for path in sorted((ROOT/'results').rglob('*.json'))+sorted(HERE.rglob('*.json')):
        if OUT in path.parents:continue
        try:collect(json.loads(path.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    novel=sorted([f for f in pool if normalized(f) not in history],key=lambda f:sha256(f.encode()).hexdigest())
    report=dict(source_revision=REVISION,source_url='https://github.com/Cyan4973/xxHash/tree/'+REVISION,
        source_sha256={name:sha256((OUT/name).read_bytes()).hexdigest() for name in ['xxhash.h','LICENSE','wrapper.c']},
        flags=flags,compiler=subprocess.check_output([PREFIX+'gcc','-dumpfullversion'],text=True).strip(),elf_sha256=sha256(elf.read_bytes()).hexdigest(),
        pool=[dict(formula=f,functions=sorted(pool[f]),normalized_new=normalized(f) not in history) for f in sorted(pool)],
        pool_count=len(pool),novel_count=len(novel),sample=novel[:16],selection='First up to16 normalized-new formulas by SHA256 before predictions or labels.',
        history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        scope='Static RV32IM/O2 extraction, four distinct instruction limit, uniform instruction counts. ELF disassembled only, never executed; dummy memcpy address. No hash correctness, runtime-frequency or processor-speedup claim.',
        next_budget=dict(full_pool_partial_synthesis_limit=64,sample_target_labels=len(novel[:16]),fits=0,workers=1))
    with (OUT/'inventory.json').open('x') as f:json.dump(report,f,indent=2)
    with ZipFile(OUT/'build-evidence.zip','x',ZIP_DEFLATED) as z:z.write(elf,'xxhash.elf')
    print(json.dumps({k:report[k] for k in ['pool_count','novel_count','sample','next_budget']},indent=2))

if __name__=='__main__':main()
