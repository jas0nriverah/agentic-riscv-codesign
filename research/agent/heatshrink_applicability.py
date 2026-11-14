"""Label-free applicability audit on pinned heatshrink RV32 decoder computations."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from shift_coverage import ROOT, HERE, normalized
from shift_expert import applies

REVISION = '7d419e1fa4830d0b919b9b6a91fe2fb786cf3280'
OUT = HERE / 'heatshrink-transfer'
WORK = ROOT / 'generated/heatshrink-transfer'
PREFIX = str(ROOT.parent / 'toolchains/xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-')

def main():
    sys.path.insert(0, str(ROOT / 'src'))
    from candidates import readProgram, extractCandidates
    WORK.mkdir(parents=True, exist_ok=True)
    elf = WORK / 'decoder.elf'
    flags = ['-march=rv32im', '-mabi=ilp32', '-O2', '-ffreestanding', '-fno-builtin',
             '-DHEATSHRINK_DYNAMIC_ALLOC=0', str(OUT / 'heatshrink_decoder.c'), '-nostdlib',
             '-Wl,-e,heatshrink_decoder_poll', '-Wl,--defsym,memset=0x200000',
             '-Wl,--defsym,memcpy=0x200100', '-o', str(elf)]
    subprocess.run([PREFIX + 'gcc', *flags], check=True, timeout=30)
    program = readProgram(elf, PREFIX + 'objdump')
    pool = {}
    for symbol in sorted({r['symbol'] for r in program.values()}):
        body = {pc:r for pc,r in program.items() if r['symbol']==symbol}
        for row in extractCandidates(body, Counter({pc:1 for pc in body}), {min(body)}, 4):
            pool.setdefault(row['formula'], set()).add(symbol)
    history = set()
    def collect(value):
        if isinstance(value, str) and '(' in value:
            try: history.add(normalized(value))
            except ValueError: pass
        elif isinstance(value, list):
            for item in value: collect(item)
        elif isinstance(value, dict):
            for item in value.values(): collect(item)
    for path in sorted((ROOT/'results').rglob('*.json')) + sorted(HERE.rglob('*.json')):
        if OUT in path.parents: continue
        try: collect(json.loads(path.read_text()))
        except (ValueError, UnicodeDecodeError): pass
    ordered = sorted(pool, key=lambda f:sha256(f.encode()).hexdigest())
    novel = [f for f in ordered if normalized(f) not in history]
    selected = novel[:16]
    report = dict(source_url='https://github.com/atomicobject/heatshrink', source_revision=REVISION,
        source_sha256={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.iterdir()) if p.suffix in ('.c','.h') or p.name=='LICENSE'},
        script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        expert_sha256=sha256((HERE/'shift_expert.py').read_bytes()).hexdigest(),
        compiler=subprocess.check_output([PREFIX+'gcc','-dumpfullversion'], text=True).strip(),
        flags=flags, elf_sha256=sha256(elf.read_bytes()).hexdigest(),
        history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        normalized_history_count=len(history), pool_count=len(pool), novel_count=len(novel),
        eligible_pool_count=sum(applies(f) for f in pool), eligible_novel_count=sum(applies(f) for f in novel),
        selected=selected, eligible_selected_count=sum(applies(f) for f in selected),
        pool=[dict(formula=f, functions=sorted(pool[f]), eligible=applies(f), normalized_new=f in novel) for f in ordered],
        selection='First up to16 normalized-new formulas by SHA256, without predictions or labels',
        compute=dict(fits=0,synthesis=0),
        scope='Static decoder disassembly only; uniform visits; ELF never executed. memcpy/memset are dummy link addresses. No application correctness, dynamic hotness or speedup claim. Normalization only excludes direct shift-count modulo32 duplicates.')
    with (OUT/'applicability.json').open('x') as stream: json.dump(report, stream, indent=2)
    print(json.dumps({k:v for k,v in report.items() if k.endswith('_count')},indent=2))

if __name__=='__main__': main()
