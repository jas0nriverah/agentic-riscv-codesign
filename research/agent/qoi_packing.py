"""Pack all archived QOI netlists with one fixed local iCE40 configuration."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from time import monotonic
from zipfile import ZipFile, ZIP_DEFLATED
from qoi_resources import audit, ROOT

OUT=ROOT/'qoi-packing'
WORK=ROOT.parents[1]/'generated/qoi-packing'

def run():
    OUT.mkdir(exist_ok=True); WORK.mkdir(parents=True,exist_ok=True)
    if (OUT/'outcome.json').exists() or (OUT/'evidence.zip').exists(): raise FileExistsError('Preserve existing packing evidence')
    resources=audit()['rows']; binary=Path(shutil.which('nextpnr-ice40')).resolve()
    rows=[]; start=monotonic(); counters=Counter()
    for i,row in enumerate(resources):
        cohort=row['cohort']; local_index=counters[cohort]; counters[cohort]+=1
        folder=WORK/str(i); folder.mkdir(exist_ok=True)
        with ZipFile(ROOT/cohort/'evidence.zip') as archive:
            data=archive.read(f'labels/{local_index}/ice40-netlist.json')
        (folder/'mapped.json').write_bytes(data)
        args=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'mapped.json'),
              '--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        result=subprocess.run(args,capture_output=True,text=True,timeout=15)
        (folder/'pack.log').write_text(result.stdout+result.stderr)
        if result.returncode: raise RuntimeError(f'Packing failed at {i}; preserve log')
        packed=json.loads((folder/'packed.json').read_text())
        counts=Counter(c['type'] for c in packed['modules']['top']['cells'].values())
        rows.append(dict(**row,packed_logic_cells=counts['ICESTORM_LC'],packed_cell_types=dict(counts),
                         mapped_sha256=sha256(data).hexdigest(),command=args))
    freeze=json.loads((ROOT/'carry-qoi/freeze.json').read_text())
    assert freeze['formulas']==[r['formula'] for r in rows]
    caps={}
    for cap in (32,64,128):
        estimate=[max(a,b) for a,b in zip(freeze['predictions']['routed'],freeze['lut_predictions'],strict=True)]
        caps[cap]=dict(lower_bound_fits_but_packed_exceeds=[i for i,r in enumerate(rows) if r['mapped_lc_lower_bound']<=cap<r['packed_logic_cells']],
                       false_accept=[i for i,(p,r) in enumerate(zip(estimate,rows)) if p<=cap<r['packed_logic_cells']],
                       false_reject=[i for i,(p,r) in enumerate(zip(estimate,rows)) if p>cap>=r['packed_logic_cells']])
    with ZipFile(OUT/'evidence.zip','x',ZIP_DEFLATED) as archive:
        for p in sorted(WORK.glob('*/*')):
            if p.is_file(): archive.write(p,p.relative_to(WORK))
    report=dict(scope='Retrospective pack-only HX8K CT256 isolated datapaths with automatic IO. No placement, routing, timing or CPU integration claim.',
                binary=str(binary),binary_sha256=sha256(binary.read_bytes()).hexdigest(),
                version=subprocess.check_output([str(binary),'--version'],stderr=subprocess.STDOUT,text=True),
                elapsed_seconds=monotonic()-start,rows=rows,caps=caps,
                evidence_sha256=sha256((OUT/'evidence.zip').read_bytes()).hexdigest())
    with (OUT/'outcome.json').open('x') as f: json.dump(report,f,indent=2); f.write('\n')
    print(json.dumps(caps,indent=2))

if __name__=='__main__': run()
