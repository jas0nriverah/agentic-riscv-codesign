"""Find information lost by the eight-count addition representation."""
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from lut_semantics import semantic_counts
from chained_add_router import covered
from commuted_add_router import commuted_covered
HERE=Path(__file__).resolve().parent

def run():
    paths=['lut-semantic-diagnosis/outcome.json','extreme-add-coverage/packed-freeze.json','extreme-add-coverage/outcome.json','extreme-add-coverage/feature-evidence.zip','extreme-add-model/outcome.json']
    def read(p):return json.loads((HERE/p).read_text())
    rows=[dict(formula=r['formula'],label=r['label'],features=r['semantic'],role='training') for r in read(paths[0])['rows'] if r['role']=='training']
    forms=read(paths[1])['formulas'];labels=read(paths[2])['packed_labels']
    with ZipFile(HERE/paths[3]) as z:
        for i,(f,y) in enumerate(zip(forms,labels,strict=True)):
            rows.append(dict(formula=f,label=y,features=semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate']),role='training'))
    for panel,r in read(paths[4])['results'].items():
        fp=f'{panel}/packed-freeze.json';yp=f'{panel}/outcome.json';paths.extend([fp,yp])
        for f,y,v in zip(read(fp)['formulas'],read(yp)['packed_labels'],r['semantic_features'],strict=True):
            if covered(f) or commuted_covered(f):rows.append(dict(formula=f,label=y,features=v,role=panel))
    groups=defaultdict(list)
    for r in rows:groups[tuple(r['features'])].append(r)
    collisions=[]
    for vector,rs in groups.items():
        if len({r['label'] for r in rs})>1:
            ys=sorted(r['label'] for r in rs);median=ys[len(ys)//2]
            collisions.append(dict(features=vector,rows=rs,label_range=max(ys)-min(ys),minimum_absolute_error_sum=sum(abs(y-median) for y in ys),training_labels=sorted({r['label'] for r in rs if r['role']=='training'})))
    out=HERE/'semantic-collision-audit';out.mkdir(exist_ok=True)
    obj=dict(scope='Consumed feature-identifiability diagnostic; only addition-routed evaluation rows, plus training corpus. No fitting or independent validation.',source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),rows=len(rows),conflicting_groups=len(collisions),collisions=sorted(collisions,key=lambda g:-g['label_range']))
    with (out/'outcome.json').open('x') as f:json.dump(obj,f,indent=2);f.write('\n')
    print('rows',len(rows),'conflicting groups',len(collisions))
    for g in obj['collisions'][:5]:print(g['features'],'range',g['label_range'],'training',g['training_labels'],'rows',len(g['rows']))
if __name__=='__main__':run()
