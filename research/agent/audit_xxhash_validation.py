"""Independent archive and prediction replay for the application fallback test."""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile
import joblib
import numpy as np
from prelut_compact_features import features

HERE=Path(__file__).resolve().parent
OUT=HERE/'xxhash-application'

def audit():
    raw=(OUT/'packed-freeze.json').read_bytes();f=json.loads(raw);o=json.loads((OUT/'outcome.json').read_text());coverage=json.loads((OUT/'coverage.json').read_text())
    if sha256(raw).hexdigest()!=o['freeze_sha256']:raise ValueError('Freeze changed')
    for name,digest in f['source_sha256'].items():
        if sha256((OUT/name).read_bytes()).hexdigest()!=digest:raise ValueError('Source changed')
    modelpath=HERE/'prelut-fresh-validation/models.joblib'
    if sha256(modelpath.read_bytes()).hexdigest()!=coverage['model_sha256']:raise ValueError('Model changed')
    m=joblib.load(modelpath);indices={r['formula']:i for i,r in enumerate(coverage['rows'])};labels=[]
    with ZipFile(OUT/'packing-evidence.zip') as packed,ZipFile(OUT/'test-evidence.zip') as measured,ZipFile(OUT/'feature-evidence.zip') as pre:
        for i,formula in enumerate(f['formulas']):
            j=indices[formula]
            if pre.read(f'{j}/candidate.v')!=measured.read(f'labels/{i}/candidate.v'):raise ValueError('RTL identity mismatch')
            x=np.asarray(features(json.loads(pre.read(f'{j}/gates.json'))['modules']['candidate'])[:8])
            if not np.any((x<m['low'])|(x>m['high'])):raise ValueError('Unexpected supported circuit')
            p=float(m['forest'].predict([x])[0])
            if any(pred[i]!=p for pred in f['predictions'].values()):raise ValueError('Prediction replay mismatch')
            net=json.loads(packed.read(f'test/labels/{i}/packed.json'))['modules']['top']['cells'];count=sum(c['type']=='ICESTORM_LC' for c in net.values())
            logged=int(re.search(r'ICESTORM_LC:\s+(\d+)/',packed.read(f'test/labels/{i}/pack.log').decode()).group(1))
            if count!=logged or count!=o['packed_labels'][i]:raise ValueError('Label mismatch')
            labels.append(count)
    p=f['predictions']['control'];e=[abs(a-b) for a,b in zip(p,labels)];positive=[100*v/y for v,y in zip(e,labels) if y>0]
    metrics=dict(mae=sum(e)/len(e),worst_under=max(0,max(y-a for a,y in zip(p,labels))),worst_over=max(0,max(a-y for a,y in zip(p,labels))),mape_positive_targets=sum(positive)/len(positive) if positive else None,mape_target_count=len(positive),zero_target_count=sum(y==0 for y in labels),caps={str(c):dict(false_accept=sum(a<=c<y for a,y in zip(p,labels)),false_reject=sum(y<=c<a for a,y in zip(p,labels))) for c in [32,64,128]})
    if metrics!=o['metrics']:raise ValueError('Metrics mismatch')
    return dict(metrics=metrics,rtl_checks=o['rtl_checks'],rows=[dict(formula=fm,predicted=pr,measured=y,absolute_error=er) for fm,pr,y,er in zip(f['formulas'],p,labels,e)],
                source_hashes_verified=True,model_replay_exact=True,feature_measurement_rtl_identical=True,packed_counts_and_logs_verified=True,
                interpretation='Identical fallback predictions on all16 circuits. No residual improvement, fresh application accuracy gain, or safety guarantee.')

if __name__=='__main__':print(json.dumps(audit(),indent=2))
