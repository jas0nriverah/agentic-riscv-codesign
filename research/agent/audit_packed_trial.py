"""Recompute paired packed-trial gates from frozen predictions and archived labels."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile


def audit(folder, candidate="coverage", reference="control"):
    folder=Path(folder)
    raw=(folder/'packed-freeze.json').read_bytes(); frozen=json.loads(raw)
    outcome=json.loads((folder/'outcome.json').read_text())
    if sha256(raw).hexdigest()!=outcome['freeze_sha256']:raise ValueError('Prediction freeze changed')
    for name,digest in frozen['source_sha256'].items():
        if sha256((folder/name).read_bytes()).hexdigest()!=digest:raise ValueError('Frozen source changed: '+name)
    y=outcome['packed_labels']
    if len(y)!=16 or len(frozen['formulas'])!=16:raise ValueError('Expected four groups of four')
    with ZipFile(folder/'packing-evidence.zip') as z:
        for i,label in enumerate(y):
            prefix=f'test/labels/{i}/'
            cells=json.loads(z.read(prefix+'packed.json'))['modules']['top']['cells']
            count=Counter(c['type'] for c in cells.values())['ICESTORM_LC']
            logged=int(re.search(r'ICESTORM_LC:\s+(\d+)/',z.read(prefix+'pack.log').decode()).group(1))
            if not label==count==logged:raise ValueError('Packed evidence mismatch')
    metrics={}
    for arm,p in frozen['predictions'].items():
        if len(p)!=len(y):raise ValueError('Prediction length mismatch')
        e=[abs(a-b) for a,b in zip(p,y)]
        metrics[arm]=dict(mae=sum(e)/len(e),template_mae=[sum(e[i:i+4])/4 for i in range(0,16,4)],worst_under=max(0,max(b-a for a,b in zip(p,y))),worst_over=max(0,max(a-b for a,b in zip(p,y))),caps={str(c):dict(false_accept=sum(a<=c<b for a,b in zip(p,y)),false_reject=sum(b<=c<a for a,b in zip(p,y))) for c in (32,64,128)})
        stored=outcome['metrics'][arm]
        for key in ('mae','worst_under','worst_over'):
            if abs(metrics[arm][key]-stored[key])>1e-10:raise ValueError('Stored metric mismatch')
        if metrics[arm]['caps']!=stored['caps']:raise ValueError('Stored budget counts mismatch')
        if any(abs(a-b)>1e-10 for a,b in zip(metrics[arm]['template_mae'],stored['template_mae'])):raise ValueError('Stored subgroup mismatch')
    if candidate not in metrics or reference not in metrics or candidate == reference:raise ValueError('Invalid comparison arms')
    a,b=metrics[reference],metrics[candidate]; reasons=[]
    if b['mae']>a['mae']:reasons.append('Aggregate MAE regression')
    for i,(old,new) in enumerate(zip(a['template_mae'],b['template_mae'])):
        if new>old:reasons.append(f'Subgroup {i+1} MAE regression: {old:.6f} -> {new:.6f}')
    for c in ('32','64','128'):
        for k in ('false_accept','false_reject'):
            if b['caps'][c][k]>a['caps'][c][k]:reasons.append(f'Cap {c} {k} regression')
    return dict(candidate=candidate,reference=reference,scope='Numerical and archive consistency audit, not independent semantic proof or application generalization',decision='reject' if reasons else 'passes_panel_gate',reasons=reasons,metrics=metrics,rtl_checks=outcome['rtl_checks'],source_sha256={name:sha256((folder/name).read_bytes()).hexdigest() for name in ('plan.json','packed-freeze.json','outcome.json','packing-evidence.zip','test-evidence.zip')})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);p.add_argument('--candidate',default='coverage');p.add_argument('--reference',default='control');args=p.parse_args()
    print(json.dumps(audit(args.folder,args.candidate,args.reference),indent=2))
