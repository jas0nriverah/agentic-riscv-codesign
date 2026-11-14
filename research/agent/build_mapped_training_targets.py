"""Recover mapped and packed targets for the fixed112-row training corpus."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
from isaforge.rtl import generate_rtl
from lut_semantics import semantic_counts
HERE=Path(__file__).resolve().parent

def run():
    hashes={};rows=[]
    def read(path):
        p=HERE/path;hashes[path]=sha256(p.read_bytes()).hexdigest();return json.loads(p.read_text())
    semantic={r['formula']:r['semantic'] for r in read('lut-semantic-diagnosis/outcome.json')['rows'] if r['role']=='training'}
    def add(formula,label,panel,stage,index,vector):
        mp=f'{panel}/{stage}-evidence.zip';pp=f'{panel}/'+('training-packed-evidence.zip' if stage=='train' else 'packing-evidence.zip')
        for p in (mp,pp):
            if p not in hashes:hashes[p]=sha256((HERE/p).read_bytes()).hexdigest()
        with ZipFile(HERE/mp) as z:
            if z.read(f'labels/{index}/candidate.v')!=generate_rtl(formula).encode():raise ValueError('RTL identity mismatch')
            raw=z.read(f'labels/{index}/ice40-netlist.json');m=json.loads(raw)['modules']['candidate'];counts=Counter(c['type'] for c in m['cells'].values())
        with ZipFile(HERE/pp) as z:
            packed=z.read(f'{stage}/labels/{index}/packed.json');cells=json.loads(packed)['modules']['top']['cells'];target=sum(c['type']=='ICESTORM_LC' for c in cells.values())
        if target!=label:raise ValueError('Packed label mismatch')
        lut=counts['SB_LUT4']
        rows.append(dict(formula=formula,features=vector,packed_cells=target,mapped_lut4=lut,mapped_carry=counts['SB_CARRY'],packing_increment=target-lut,panel=panel,stage=stage,index=index,mapped_archive=mp,packed_archive=pp,mapped_netlist_sha256=sha256(raw).hexdigest(),packed_netlist_sha256=sha256(packed).hexdigest()))
    indexes=Counter()
    for r in read('prelut-development-corpus/outcome.json')['rows']:
        key=(r['panel'],r['stage']);i=indexes[key];indexes[key]+=1
        add(r['formula'],r['label'],*key,i,semantic[r['formula']])
    for panel in ('xxhash-application','chained-add-coverage','extreme-add-coverage'):
        f=read(panel+'/packed-freeze.json');labels=read(panel+'/outcome.json')['packed_labels']
        for i,(form,y) in enumerate(zip(f['formulas'],labels,strict=True)):
            if panel=='extreme-add-coverage':
                p=panel+'/feature-evidence.zip';hashes[p]=sha256((HERE/p).read_bytes()).hexdigest()
                with ZipFile(HERE/p) as z:v=semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate'])
            else:v=semantic[form]
            add(form,y,panel,'test',i,v)
    expected=read('extreme-add-model/outcome.json')['training_formulas']
    if [r['formula'] for r in rows]!=expected or len(rows)!=112:raise ValueError('Training corpus mismatch')
    reserved=read('extreme-add-coverage/plan.json')['reserved_validation']
    if set(expected)&set(reserved):raise ValueError('Reserved overlap')
    old=read('residual-resolution/outcome.json')
    for panel in old['results']:
        if set(expected)&set(read(panel+'/packed-freeze.json')['formulas']):raise ValueError('Evaluation overlap')
    out=HERE/'mapped-training-targets';out.mkdir(exist_ok=True)
    histogram=dict(sorted(Counter(r['packing_increment'] for r in rows).items()))
    with (out/'outcome.json').open('x') as f:json.dump(dict(scope='Training-only auxiliary targets from existing synthesis archives, never inference inputs. No new measurements.',source_sha256=hashes,implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),rows=rows,packing_increment_histogram=histogram),f,indent=2);f.write('\n')
    print('verified training rows',len(rows),'packing increments',histogram)
if __name__=='__main__':run()
