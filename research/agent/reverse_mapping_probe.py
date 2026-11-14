"""Consumed-data probe of pre-LUT Yosys representations; no model fitting."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import time
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'reverse-regime-validation'
OUT=HERE/'reverse-mapping-probe'
WORK=ROOT/'generated/reverse-mapping-probe'


def main():
    OUT.mkdir(exist_ok=True);WORK.mkdir(parents=True,exist_ok=True)
    if (OUT/'outcome.json').exists():raise ValueError('Preserve existing probe')
    binary=Path(shutil.which('yosys')).resolve()
    frozen=json.loads((SOURCE/'packed-freeze.json').read_text())
    rows=[];started=time.monotonic()
    with ZipFile(SOURCE/'test-evidence.zip') as source, ZipFile(OUT/'evidence.zip','x',ZIP_DEFLATED) as evidence:
        for i,formula in enumerate(frozen['formulas']):
            folder=WORK/str(i);folder.mkdir(exist_ok=True)
            (folder/'candidate.v').write_bytes(source.read(f'labels/{i}/candidate.v'))
            script='read_verilog candidate.v\nsynth_ice40 -top candidate -run begin:map_ffram\nselect candidate\nwrite_json -selected coarse.json\nselect *\nsynth_ice40 -top candidate -run map_gates:map_ffs\nselect candidate\nwrite_json -selected gates.json\n'
            (folder/'probe.ys').write_text(script)
            begin=time.monotonic()
            run=subprocess.run([str(binary),'-Q','-T','-s','probe.ys'],cwd=folder,capture_output=True,text=True,timeout=15)
            (folder/'probe.log').write_text(run.stdout+run.stderr)
            if run.returncode:raise RuntimeError(run.stderr)
            stages={}
            for stage in ['coarse','gates']:
                net=json.loads((folder/(stage+'.json')).read_text())['modules']['candidate']
                counts=Counter(c['type'] for c in net['cells'].values())
                alus=[dict(parameters=c['parameters'],constant_bits={port:sum(isinstance(b,str) for b in bits) for port,bits in c['connections'].items()}) for c in net['cells'].values() if c['type']=='$alu']
                stages[stage]=dict(cell_types=dict(sorted(counts.items())),alu=alus)
            rows.append(dict(formula=formula,seconds=time.monotonic()-begin,stages=stages))
            for name in ['candidate.v','probe.ys','probe.log','coarse.json','gates.json']:
                evidence.write(folder/name,f'{i}/{name}')
    result=dict(scope='Consumed boundary-panel representation diagnosis; partial synthesis cost, no new target labels or fresh accuracy claim.',
                binary_sha256=sha256(binary.read_bytes()).hexdigest(),version=subprocess.check_output([str(binary),'-V'],text=True).strip(),
                source_sha256=sha256((SOURCE/'test-evidence.zip').read_bytes()).hexdigest(),workers=1,runs=len(rows),seconds=time.monotonic()-started,rows=rows)
    with (OUT/'outcome.json').open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(dict(runs=len(rows),seconds=result['seconds']),indent=2))

if __name__=='__main__':main()
