"""Audit fresh same-application labels and preserve consumed-panel regressions."""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile
import joblib
import numpy as np
from xxhash_coverage_expansion import predict
from review_packed import scores

HERE=Path(__file__).resolve().parent;OUT=HERE/'xxhash-coverage-expansion'

def metrics(p,y,forms):
    e=[abs(a-b) for a,b in zip(p,y,strict=True)]
    result=dict(mae=sum(e)/len(e),worst_under=max(0,max(b-a for a,b in zip(p,y))),worst_over=max(0,max(a-b for a,b in zip(p,y))))
    groups=[f.split('(',1)[0] for f in forms]
    for group in sorted(set(groups)):
        vals=[v for v,g in zip(e,groups) if g==group];result[f'root_{group}_mae']=sum(vals)/len(vals)
    for cap in [32,64,128]:
        result[f'cap{cap}_false_accept']=sum(a<=cap<b for a,b in zip(p,y));result[f'cap{cap}_false_reject']=sum(b<=cap<a for a,b in zip(p,y))
    return result

def audit():
    raw=(OUT/'packed-freeze.json').read_bytes();f=json.loads(raw);o=json.loads((OUT/'outcome.json').read_text())
    if sha256(raw).hexdigest()!=o['freeze_sha256']:raise ValueError('Freeze changed')
    for n,h in f['source_sha256'].items():
        if sha256((OUT/n).read_bytes()).hexdigest()!=h:raise ValueError('Frozen source changed')
    plan=json.loads((OUT/'plan.json').read_text())
    for n,h in plan['sources'].items():
        if sha256((HERE/n).read_bytes()).hexdigest()!=h:raise ValueError('Training source changed')
    with ZipFile(OUT/'packing-evidence.zip') as z:
        for i,y in enumerate(o['packed_labels']):
            cells=json.loads(z.read(f'test/labels/{i}/packed.json'))['modules']['top']['cells']
            count=sum(c['type']=='ICESTORM_LC' for c in cells.values());logged=int(re.search(r'ICESTORM_LC:\s+(\d+)/',z.read(f'test/labels/{i}/pack.log').decode()).group(1))
            if y!=count or count!=logged:raise ValueError('Packed label mismatch')
    model=joblib.load(OUT/'models.joblib');pred,flags=predict(model,np.asarray(f['features']))
    for name,p in pred.items():
        if p!=f['predictions']['expanded_'+name]:raise ValueError('Model replay mismatch')
    if flags!=f['outside_training_range']:raise ValueError('Support replay mismatch')
    results={name:metrics(p,o['packed_labels'],f['formulas']) for name,p in f['predictions'].items()}
    regressions={name:[k for k,v in m.items() if v>results['control'][k]+1e-12] for name,m in results.items() if name!='control'}
    replay=json.loads((OUT/'consumed-replay.json').read_text());consumed={}
    for name,r in replay.items():
        before=scores(r['reference'],r['labels']);after={a:scores(p,r['labels']) for a,p in r['predictions'].items()}
        consumed[name]=dict(reference=before,candidates=after,regressions={a:[k for k,v in values.items() if v>before[k]+1e-12] for a,values in after.items()})
    return dict(metrics=results,regressions=regressions,consumed=consumed,outside_training_range=sum(flags),rtl_checks=o['rtl_checks'],model_replay_exact=True,packed_labels_verified=True)

if __name__=='__main__':print(json.dumps(audit(),indent=2))
