"""Compare fixed application extraction limits against specialist structure sizes."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import monotonic
from zipfile import ZipFile,ZIP_DEFLATED
from calibration_gate import predict,ROOT
from comparator_expert import applies as comparator
from shift_expert import applies as shift
HERE=Path(__file__).resolve().parent
PREFIX=str(ROOT.parent/'toolchains/xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-')

def distinct_operations(formula):
    found=set()
    def visit(node):
        if node.children:found.add(node.canonical())
        for child in node.children:visit(child)
    visit(predict.parse_formula(formula));return len(found)

def main():
    sys.path.insert(0,str(ROOT/'src'))
    from candidates import readProgram,extractCandidates
    out=HERE/'application-operation-audit';work=ROOT/'generated/application-operation-audit'
    out.mkdir(exist_ok=True);work.mkdir(parents=True,exist_ok=True)
    specs=[('qoi',ROOT/'generated/qoi-probe/qoi-gcc.elf','qoi-pilot/freeze.json',None),('jsmn',work/'jsmn.elf','jsmn-transfer/plan.json','jsmn-transfer/build-evidence.zip'),('heatshrink',work/'decoder.elf','heatshrink-transfer/applicability.json','heatshrink-transfer/build-evidence.zip')]
    result={};start=monotonic()
    for name,elf,receipt,archive in specs:
        r=json.loads((HERE/receipt).read_text())
        if archive:
            with ZipFile(HERE/archive) as z:elf.write_bytes(z.read(elf.name))
        expected=r.get('elf_sha256',r.get('provenance',{}).get('elf_sha256'))
        if sha256(elf.read_bytes()).hexdigest()!=expected:raise ValueError('ELF differs from recorded application')
        program=readProgram(elf,PREFIX+'objdump');panels={}
        symbols=sorted({r['symbol'] for r in program.values()})
        if name=='qoi':symbols=['qoi_encode','qoi_decode']
        elif name=='jsmn':symbols=[s for s in symbols if s.startswith('jsmn_')]
        for max_size in (4,5):
            pool={}
            for symbol in symbols:
                body={pc:r for pc,r in program.items() if r['symbol']==symbol}
                for row in extractCandidates(body,Counter({pc:1 for pc in body}),{min(body)},max_size):
                    pool.setdefault(row['formula'],set()).add(symbol)
            panels[str(max_size)]=dict(count=len(pool),shift_eligible=sum(shift(f) for f in pool),comparator_eligible=sum(comparator(f) for f in pool),formulas=[dict(formula=f,functions=sorted(pool[f]),distinct_formula_operations=distinct_operations(f)) for f in sorted(pool)])
        small={r['formula'] for r in panels['4']['formulas']};large={r['formula'] for r in panels['5']['formulas']}
        if not small<=large:raise ValueError('Extraction unexpectedly lost smaller candidates')
        result[name]=dict(elf_sha256=expected,receipt_sha256=sha256((HERE/receipt).read_bytes()).hexdigest(),panels=panels,added_formulas=sorted(large-small))
    freeze=json.loads((HERE/'comparator-expert-validation/packed-freeze.json').read_text())
    synthetic=[dict(formula=f,eligible=comparator(f),distinct_formula_operations=distinct_operations(f)) for f in freeze['formulas']]
    report=dict(applications=result,synthetic_validation=synthetic,elapsed_seconds=monotonic()-start,compute=dict(fits=0,synthesis=0),scope='Static extraction sensitivity on three previously used application sources; binaries never executed; no accuracy, runtime hotness or speedup evidence. Formula DAG operation count is structural and not a general proof of compiler reachability.',source_sha256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in ('src/candidates.py','research/agent/comparator_expert.py','research/agent/shift_expert.py')})
    with (out/'outcome.json').open('x') as f:json.dump(report,f,indent=2)
    with ZipFile(out/'binaries.zip','x',ZIP_DEFLATED) as z:
        for name,elf,_,_ in specs:z.write(elf,name+'.elf')
    print(json.dumps({name:{k:{a:b for a,b in p.items() if a!='formulas'} for k,p in v['panels'].items()} for name,v in result.items()},indent=2))
    print('Synthetic eligible operation counts:',Counter(r['distinct_formula_operations'] for r in synthetic if r['eligible']))

if __name__=='__main__':main()
