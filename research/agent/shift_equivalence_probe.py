"""Check semantic equivalence and physical-label invariance for shift offsets."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile,ZIP_DEFLATED
import z3
import carry_coverage as native
HERE=Path(__file__).resolve().parent
native.OUT=HERE/'shift-equivalence';native.WORK=native.ROOT/'generated/shift-equivalence'
OFFSETS=(-92,4,36,-28)

def run():
    if (native.OUT/'outcome.json').exists():raise FileExistsError('Preserve finished probe')
    forms=[f'sll(in0,addi(in1,{k}))' for k in OFFSETS]
    x,y=z3.BitVecs('x y',32);proofs=[]
    for k in OFFSETS:
        solver=z3.Solver();solver.set(timeout=5000)
        solver.add((x << ((y+z3.BitVecVal(-92,32))&31)) != (x << ((y+z3.BitVecVal(k,32))&31)))
        result=solver.check()
        if result!=z3.unsat:raise ValueError('Equivalence not proved')
        proofs.append(dict(offset=k,result=str(result)))
    native.save('plan.json',dict(formulas=forms,offsets=OFFSETS,scope='Diagnostic semantically equivalent variants of a consumed application circuit, not fresh evaluation',solver=z3.get_version_string(),proofs=proofs))
    result=native.measure('probe',forms)
    binary=Path(shutil.which('nextpnr-ice40')).resolve()
    assert sha256(binary.read_bytes()).hexdigest()==json.loads((HERE/'qoi-packing/outcome.json').read_text())['binary_sha256']
    packed=[]
    for i in range(len(forms)):
        folder=native.WORK/'probe/labels'/str(i)
        command=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'ice40-netlist.json'),'--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        r=subprocess.run(command,capture_output=True,text=True,timeout=15);log=r.stdout+r.stderr
        if r.returncode:raise RuntimeError(log)
        (folder/'pack.log').write_text(log)
        cells=json.loads((folder/'packed.json').read_text())['modules']['top']['cells']
        n=Counter(c['type'] for c in cells.values())['ICESTORM_LC'];assert n==int(re.search(r'ICESTORM_LC:\s+(\d+)/',log).group(1));packed.append(n)
    with ZipFile(native.OUT/'packing-evidence.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((native.WORK/'probe/labels').glob('*/*')):
            if p.name in ('packed.json','pack.log'):z.write(p,p.relative_to(native.WORK))
    original=json.loads((HERE/'jsmn-transfer/packed-freeze.json').read_text())
    labels=json.loads((HERE/'jsmn-transfer/outcome.json').read_text())['packed_labels']
    assert packed[0]==labels[original['formulas'].index(forms[0])]
    native.save('outcome.json',dict(**result,packed_labels=packed,source_circuit_reproduced=True,all_equivalent_labels_equal=len(set(packed))==1))
    print(json.dumps(dict(formulas=forms,packed=packed,proofs=proofs),indent=2))

if __name__=='__main__':run()
