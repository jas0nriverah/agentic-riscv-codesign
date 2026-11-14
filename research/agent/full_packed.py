"""Packed-target model on the complete original fitting population."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from calibration_gate import ROOT,predict

HERE=Path(__file__).resolve().parent; OUT=HERE/'full-packed'; WORK=ROOT/'generated/full-packed'

def run():
    OUT.mkdir(exist_ok=True); WORK.mkdir(parents=True,exist_ok=True)
    if (OUT/'outcome.json').exists(): raise FileExistsError('Preserve completed run')
    manifest=json.loads((HERE/'recovered-training/manifest.json').read_text())
    archive_path=HERE/'recovered-training/evidence.zip'
    assert sha256(archive_path.read_bytes()).hexdigest()==manifest['evidence_sha256']
    binary=Path(shutil.which('nextpnr-ice40')).resolve()
    assert sha256(binary.read_bytes()).hexdigest()==json.loads((HERE/'qoi-packing/outcome.json').read_text())['binary_sha256']
    labels=[]
    with ZipFile(archive_path) as archive:
        for row in manifest['rows']:
            i=row['index']; folder=WORK/str(i); folder.mkdir(exist_ok=True)
            name=f'{i}/ice40-netlist.json'; data=archive.read(name)
            assert sha256(data).hexdigest()==row['members'][name]
            (folder/'mapped.json').write_bytes(data)
            command=[str(binary),'--hx8k','--package','ct256','--json',str(folder/'mapped.json'),'--pack-only','--pcf-allow-unconstrained','--seed','1','--threads','1','--write',str(folder/'packed.json')]
            r=subprocess.run(command,capture_output=True,text=True,timeout=15); log=r.stdout+r.stderr
            (folder/'pack.log').write_text(log)
            if r.returncode: raise RuntimeError(f'Packing failed at {i}')
            cells=json.loads((folder/'packed.json').read_text())['modules']['top']['cells']
            count=Counter(c['type'] for c in cells.values())['ICESTORM_LC']
            assert count==int(re.search(r'ICESTORM_LC:\s+(\d+)/',log).group(1))
            labels.append(count)
    fitrows=json.loads((ROOT/'results/feature-comparison/rows.json').read_text())
    assert [r['formula'] for r in fitrows]==[r['formula'] for r in manifest['rows']]
    columns=json.loads((ROOT/'results/feature-comparison/columns.json').read_text())
    with np.load(ROOT/'results/feature-comparison/inputs.npz') as data:
        x=data['x'][:,[columns.index(c) for c in predict.runtime.mapping_columns()]]
        assert np.array_equal(data['y'],[r['lut4_count'] for r in fitrows])
    model=ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(x,labels)
    base=predict.load('base'); extractor=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=base.frozen_tool)
    panels={}
    for panel in ('qoi','packed-validation','packed-expansion','packed-structural'):
        if panel=='qoi':
            truth=json.loads((HERE/'qoi-packing/outcome.json').read_text()); forms=[r['formula'] for r in truth['rows']]; y=np.array([r['packed_logic_cells'] for r in truth['rows']])
            old=json.loads((HERE/'packed-baseline/outcome.json').read_text()); assert forms==old['formulas']; reference=np.array(old['predictions'])
        else:
            truth=json.loads((HERE/panel/'outcome.json').read_text()); f=json.loads((HERE/panel/'packed-freeze.json').read_text()); forms=f['formulas']; y=np.array(truth['packed_labels']); reference=np.array(f['predictions']['direct'])
        assert not set(forms)&{r['formula'] for r in fitrows}
        qx,_=extractor.matrix([dict(formula=s) for s in forms],workers=1)
        p=model.predict(qx[:,predict.runtime.mapping_indices()])
        def score(values):
            e=abs(values-y)
            return dict(mae=float(e.mean()),worst_under=float(max(0,max(y-values))),caps={c:dict(false_accept=int(sum((values<=c)&(y>c))),false_reject=int(sum((values>c)&(y<=c)))) for c in (32,64,128)})
        panels[panel]=dict(formulas=forms,predictions=p.tolist(),original_packed=score(reference),full_packed=score(p))
    with ZipFile(OUT/'evidence.zip','x',ZIP_DEFLATED) as archive:
        for p in sorted(WORK.glob('[0-9]*/*')):
            if p.name in ('packed.json','pack.log'): archive.write(p,p.relative_to(WORK))
    result=dict(scope='Retrospective evaluation on consumed panels; fixed full original 1665-row fitting population',training_labels=labels,panels=panels,binary_sha256=sha256(binary.read_bytes()).hexdigest(),source_manifest_sha256=sha256((HERE/'recovered-training/manifest.json').read_bytes()).hexdigest(),evidence_sha256=sha256((OUT/'evidence.zip').read_bytes()).hexdigest())
    with (OUT/'outcome.json').open('x') as f: json.dump(result,f,indent=2); f.write('\n')
    print(json.dumps({k:{a:v[a] for a in ('original_packed','full_packed')} for k,v in panels.items()},indent=2))

if __name__=='__main__': run()
