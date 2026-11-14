"""Train one packed-cell regressor from archived training netlists; QOI diagnostic only."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
from time import monotonic
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from calibration_gate import ROOT,predict
from resource_evidence import inventory,blob

HERE=Path(__file__).resolve().parent
OUT=HERE/'packed-baseline'
WORK=ROOT/'generated/packed-baseline'

def run():
    OUT.mkdir(exist_ok=True); WORK.mkdir(parents=True,exist_ok=True)
    if (OUT/'outcome.json').exists(): raise FileExistsError('Preserve completed experiment')
    _,verified=inventory(); rows=[]; xs=[]; seen=set(); sources=json.loads(blob('research/agent/carry-baseline.json'))['sources']
    binary=Path(shutil.which('nextpnr-ice40')).resolve(); start=monotonic()
    def pack(formula,data,features):
        if formula in seen: return
        seen.add(formula); folder=WORK/str(len(rows)); folder.mkdir(exist_ok=True)
        (folder/'mapped.json').write_bytes(data)
        command=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'mapped.json'),'--pack-only',
                 '--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
        r=subprocess.run(command,capture_output=True,text=True,timeout=15)
        log=r.stdout+r.stderr; (folder/'pack.log').write_text(log)
        if r.returncode: raise RuntimeError('Packing failure: '+str(folder))
        packed=json.loads((folder/'packed.json').read_text())
        count=Counter(c['type'] for c in packed['modules']['top']['cells'].values())['ICESTORM_LC']
        assert count==int(re.search(r'ICESTORM_LC:\s+(\d+)/',log).group(1))
        rows.append(dict(formula=formula,packed_logic_cells=count,mapped_sha256=sha256(data).hexdigest(),command=command)); xs.append(features)
    for source in sources:
        path=source['path']; candidates=json.loads(blob(path+'/candidates.json'))
        x=predict.matrix(candidates,json.loads(blob(path+'/features.json')))
        with ZipFile(BytesIO(blob(path+'/raw-evidence.zip'))) as archive:
            netlists={sha256(archive.read(n)).hexdigest():n for n in archive.namelist() if n.endswith('ice40-netlist.json')}
            for row,features in zip(candidates,x): pack(row['formula'],archive.read(netlists[verified[row['formula']]['netlist_sha256']]),features)
    extra=json.loads((HERE/'carry-coverage/plan.json').read_text())['train']
    model=predict.load('base'); erows=[dict(formula=f) for f in extra]
    ex,_=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=model.frozen_tool).matrix(erows,workers=1)
    with ZipFile(HERE/'carry-coverage/train-evidence.zip') as archive:
        for i,(f,x) in enumerate(zip(extra,ex)): pack(f,archive.read(f'labels/{i}/ice40-netlist.json'),x)
    assert len(rows)==272
    qoi=json.loads((HERE/'qoi-packing/outcome.json').read_text())
    assert sha256(binary.read_bytes()).hexdigest()==qoi['binary_sha256']
    assert not seen.intersection(r['formula'] for r in qoi['rows'])
    qx,_=predict.runtime.FeatureExtractor(ROOT/'generated/carry-baseline-features',frozen_tool=model.frozen_tool).matrix(qoi['rows'],workers=1)
    idx=predict.runtime.mapping_indices()
    forest=ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(np.asarray(xs)[:,idx],[r['packed_logic_cells'] for r in rows])
    prediction=forest.predict(qx[:,idx]); y=np.array([r['packed_logic_cells'] for r in qoi['rows']])
    old=json.loads((HERE/'carry-qoi/freeze.json').read_text())
    assert old['formulas']==[r['formula'] for r in qoi['rows']]
    reference=np.maximum(old['predictions']['routed'],old['lut_predictions'])
    def score(p):
        return dict(mae=float(abs(p-y).mean()),worst_under=float(max(0,max(y-p))),caps={c:dict(false_accept=int(sum((p<=c)&(y>c))),false_reject=int(sum((p>c)&(y<=c)))) for c in (32,64,128)})
    with ZipFile(OUT/'evidence.zip','x',ZIP_DEFLATED) as archive:
        for p in sorted(WORK.glob('[0-9]*/*')):
            if p.is_file(): archive.write(p,p.relative_to(WORK))
    result=dict(scope='Retrospective consumed-QOI evaluation of a fixed packed-cell target; no physical placement or timing claim',
                metrics=dict(resource_surrogate=score(reference),packed_forest=score(prediction)),training=rows,
                predictions=prediction.tolist(),formulas=old['formulas'],binary_sha256=qoi['binary_sha256'],elapsed_seconds=monotonic()-start,
                evidence_sha256=sha256((OUT/'evidence.zip').read_bytes()).hexdigest())
    with (OUT/'outcome.json').open('x') as f: json.dump(result,f,indent=2); f.write('\n')
    print(json.dumps(result['metrics'],indent=2))

if __name__=='__main__': run()
