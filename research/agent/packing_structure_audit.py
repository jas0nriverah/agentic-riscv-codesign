"""Post-synthesis diagnostic only; mapped/packed features are not predictor inputs."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
HERE=Path(__file__).resolve().parent
PANELS=('chained-add-validation','lz4-validation','commuted-add-boundary')

def describe(module):
    cells=[c for c in module['cells'].values() if c['type']=='ICESTORM_LC']
    carry=[c for c in cells if int(c['parameters'].get('CARRY_ENABLE','0'),2)]
    dff=[c for c in cells if int(c['parameters'].get('DFF_ENABLE','0'),2)]
    return dict(total=len(cells),carry_enabled=len(carry),carry_disabled=len(cells)-len(carry),dff_enabled=len(dff),carry_lut_inits=dict(Counter(c['parameters'].get('LUT_INIT','') for c in carry)))

def run():
    old=json.loads((HERE/'residual-resolution/outcome.json').read_text());rows=[];hashes={}
    for panel in PANELS:
        root=HERE/panel;freeze=json.loads((root/'packed-freeze.json').read_text());labels=json.loads((root/'outcome.json').read_text())['packed_labels']
        for name in ('packing-evidence.zip','test-evidence.zip','packed-freeze.json','outcome.json'):
            p=root/name;hashes[str(p.relative_to(HERE))]=sha256(p.read_bytes()).hexdigest()
        with ZipFile(root/'packing-evidence.zip') as packed,ZipFile(root/'test-evidence.zip') as mapped:
            for i,(formula,y) in enumerate(zip(freeze['formulas'],labels,strict=True)):
                pm=json.loads(packed.read(f'test/labels/{i}/packed.json'))['modules']['top']
                mm=json.loads(mapped.read(f'labels/{i}/ice40-netlist.json'))['modules']['candidate']
                summary=describe(pm)
                if summary['total']!=y:raise ValueError('Packed label mismatch')
                count=dict(Counter(c['type'] for c in mm['cells'].values()));prediction=old['results'][panel]['responses']['candidate'][i]['predicted_cells']
                rows.append(dict(panel=panel,index=i,formula=formula,label=y,prediction=prediction,underprediction=None if prediction is None else y-prediction,mapped_cells=count,packed=summary))
    source=HERE/'residual-resolution/outcome.json';hashes[str(source.relative_to(HERE))]=sha256(source.read_bytes()).hexdigest()
    out=HERE/'packing-structure-audit';out.mkdir(exist_ok=True)
    with (out/'outcome.json').open('x') as f:json.dump(dict(scope='Post-synthesis explanatory audit, not label-free features or causal attribution.',source_sha256=hashes,implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),rows=rows),f,indent=2);f.write('\n')
    for r in sorted(rows,key=lambda r:r['underprediction'] or 0,reverse=True)[:8]:print(r['panel'],r['index'],r['formula'],round(r['underprediction'],3),r['mapped_cells'],r['packed'])
if __name__=='__main__':run()
