"""Complete-pool pre-LUT support audit before application target labels."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import time
from zipfile import ZipFile,ZIP_DEFLATED
import joblib
import numpy as np
from isaforge.rtl import generate_rtl
from prelut_compact_features import features

HERE=Path(__file__).resolve().parent;OUT=HERE/'xxhash-application';WORK=HERE.parents[1]/'generated/xxhash-prelut'

def main():
    inventory=json.loads((OUT/'inventory.json').read_text());pool=inventory['pool']
    if len(pool)>inventory['next_budget']['full_pool_partial_synthesis_limit']:raise ValueError('Complete pool exceeds bound')
    source=HERE/'prelut-fresh-validation/models.joblib';models=joblib.load(source);binary=Path(shutil.which('yosys')).resolve()
    expected=json.loads((HERE/'prelut-development-corpus/outcome.json').read_text())['binary_sha256']
    if sha256(binary.read_bytes()).hexdigest()!=expected:raise ValueError('Yosys changed')
    rows=[];started=time.monotonic()
    with ZipFile(OUT/'feature-evidence.zip','x',ZIP_DEFLATED) as archive:
        for i,row in enumerate(pool):
            folder=WORK/str(i);folder.mkdir(parents=True,exist_ok=True)
            (folder/'candidate.v').write_text(generate_rtl(row['formula']))
            (folder/'probe.ys').write_text('read_verilog candidate.v\nsynth_ice40 -top candidate -run begin:map_ffs\nselect candidate\nwrite_json -selected gates.json\n')
            r=subprocess.run([str(binary),'-Q','-T','-s','probe.ys'],cwd=folder,capture_output=True,text=True,timeout=15)
            (folder/'probe.log').write_text(r.stdout+r.stderr)
            if r.returncode:raise RuntimeError(r.stderr)
            x=np.asarray(features(json.loads((folder/'gates.json').read_text())['modules']['candidate'])[:8]);outside=bool(np.any((x<models['low'])|(x>models['high'])))
            forest=float(models['forest'].predict([x])[0]);positive=max(0,float(models['positive'].predict([x])[0]));residual=max(0,positive+float(models['residual'].predict([x])[0]))
            rows.append(dict(**row,features=x.tolist(),outside_training_range=outside,predictions=dict(forest=forest,supported_positive=forest if outside else positive,supported_residual=forest if outside else residual)))
            for name in ['candidate.v','probe.ys','probe.log','gates.json']:archive.write(folder/name,f'{i}/{name}')
    result=dict(scope='Complete static application pool, before target measurements. Coordinate-range inclusion is not calibrated support or correctness.',
                inventory_sha256=sha256((OUT/'inventory.json').read_bytes()).hexdigest(),model_sha256=sha256(source.read_bytes()).hexdigest(),
                extractor_sha256=sha256((HERE/'prelut_compact_features.py').read_bytes()).hexdigest(),binary_sha256=expected,
                workers=1,partial_runs=len(rows),fits=0,seconds=time.monotonic()-started,inside_count=sum(not r['outside_training_range'] for r in rows),rows=rows)
    with (OUT/'coverage.json').open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))

if __name__=='__main__':main()
