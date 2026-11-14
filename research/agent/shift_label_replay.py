"""Remeasure nearby historical shift training labels under the current pipeline."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile,ZIP_DEFLATED
import carry_coverage as native
HERE=Path(__file__).resolve().parent
native.OUT=HERE/'shift-label-replay';native.WORK=native.ROOT/'generated/shift-label-replay'
OFFSETS=(-1,-11,-8,2)

def run():
    if (native.OUT/'outcome.json').exists():raise FileExistsError('Preserve finished probe')
    forms=[f'sll(in0,addi(in1,{k}))' for k in OFFSETS]
    rows=json.loads((native.ROOT/'results/feature-comparison/rows.json').read_text())
    ys=json.loads((HERE/'full-packed/outcome.json').read_text())['training_labels']
    historical=dict(zip([r['formula'] for r in rows],ys))
    targets=json.loads((HERE/'packed-baseline/outcome.json').read_text())['training']
    historical.update({r['formula']:r['packed_logic_cells'] for r in targets})
    expected=[historical[f] for f in forms]
    native.save('plan.json',dict(formulas=forms,expected=expected,scope='Historical label replay; not new independent evaluation'))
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
    native.save('outcome.json',dict(**result,packed_labels=packed,expected=expected,deltas=[a-b for a,b in zip(packed,expected)],all_reproduced=packed==expected))
    print(json.dumps(dict(formulas=forms,packed=packed,expected=expected),indent=2))

if __name__=='__main__':run()
