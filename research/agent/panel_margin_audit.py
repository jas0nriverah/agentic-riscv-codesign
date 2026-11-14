"""Leave-panel-out development stress test, not conformal coverage validation."""
import json
import math
from hashlib import sha256
from pathlib import Path
HERE=Path(__file__).resolve().parent
CAPS=(32,64,80,81,84,89,95,128)


def margin(panels, held_out):
    scores=[max(0,y-p) for name,rows in panels.items() if name!=held_out for p,y in rows if p is not None]
    if not scores:
        raise ValueError('No calibration observations')
    return max(scores)


def decide(prediction,cap,buffer):
    if type(cap) is not int or cap<=0 or not math.isfinite(buffer) or buffer<0:
        raise ValueError('Invalid cap or margin')
    if prediction is None:return 'unresolved'
    if not math.isfinite(prediction) or prediction<0:raise ValueError('Invalid prediction')
    if prediction>cap:return 'reject'
    return 'accept' if prediction+buffer<=cap else 'unresolved'


def evaluate(rows,cap,buffer):
    out=dict(accept=0,reject=0,unresolved=0,false_accept=0,false_reject=0)
    for p,y in rows:
        d=decide(p,cap,buffer);out[d]+=1
        out['false_accept']+=int(d=='accept' and y>cap)
        out['false_reject']+=int(d=='reject' and y<=cap)
    return out


def run():
    source=HERE/'residual-resolution/outcome.json'
    saved=json.loads(source.read_text());hashes={str(source.relative_to(HERE)):sha256(source.read_bytes()).hexdigest()};panels={}
    for name,r in saved['results'].items():
        path=HERE/name/'outcome.json';ys=json.loads(path.read_text())['packed_labels']
        hashes[str(path.relative_to(HERE))]=sha256(path.read_bytes()).hexdigest()
        panels[name]=[(r['responses']['candidate'][i]['predicted_cells'],y) for i,y in enumerate(ys)]
    results={}
    for name,rows in panels.items():
        q=margin(panels,name)
        results[name]=dict(margin=q,calibration_panels=[p for p in panels if p!=name],calibration_supported=sum(p is not None for k,v in panels.items() if k!=name for p,y in v),caps={cap:dict(point=evaluate(rows,cap,0),buffered=evaluate(rows,cap,q)) for cap in CAPS})
    totals={arm:{key:sum(c[arm][key] for r in results.values() for c in r['caps'].values()) for key in ('accept','reject','unresolved','false_accept','false_reject')} for arm in ('point','buffered')}
    out=HERE/'panel-margin-audit';out.mkdir(exist_ok=True)
    with (out/'outcome.json').open('x') as f:
        json.dump(dict(scope='Consumed leave-panel-out maximum positive residual diagnostic; no exchangeability guarantee, no fits or labels, no production promotion.',source_sha256=hashes,implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),results=results,totals=totals),f,indent=2);f.write('\n')
    print(totals)
    for name,r in results.items():print(name,r['margin'],sum(c['buffered']['false_accept'] for c in r['caps'].values()))

if __name__=='__main__':run()
