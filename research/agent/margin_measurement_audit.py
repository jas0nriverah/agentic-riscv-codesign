"""Fixed-budget consumed-data measurement replay with explicit unresolved cost."""
import json
from hashlib import sha256
from pathlib import Path
from panel_margin_audit import decide,margin,CAPS
HERE=Path(__file__).resolve().parent

def select(predictions,cap,buffer,policy,budget=4):
    if type(budget) is not int or budget<0:raise ValueError('Invalid budget')
    if policy not in ('boundary','unresolved_first'):raise ValueError('Unknown policy')
    keys=[]
    for i,p in enumerate(predictions):
        d=decide(p,cap,buffer)
        distance=abs(p-cap) if p is not None else float('inf')
        key=(distance,i) if policy=='boundary' else (d!='unresolved',distance,i)
        keys.append((key,i))
    return [i for _,i in sorted(keys)[:budget]]

def evaluate(rows,cap,buffer,selected):
    out=dict(measured=0,automatic_accept=0,automatic_reject=0,unresolved=0,false_accept=0,false_reject=0)
    for i,(p,y) in enumerate(rows):
        if i in selected:out['measured']+=1;continue
        d=decide(p,cap,buffer)
        out['unresolved' if d=='unresolved' else 'automatic_'+d]+=1
        out['false_accept']+=int(d=='accept' and y>cap)
        out['false_reject']+=int(d=='reject' and y<=cap)
    return out

def run():
    source=HERE/'residual-resolution/outcome.json';saved=json.loads(source.read_text());panels={};hashes={str(source.relative_to(HERE)):sha256(source.read_bytes()).hexdigest()}
    for name,r in saved['results'].items():
        path=HERE/name/'outcome.json';ys=json.loads(path.read_text())['packed_labels'];hashes[str(path.relative_to(HERE))]=sha256(path.read_bytes()).hexdigest()
        panels[name]=[(v['predicted_cells'],y) for v,y in zip(r['responses']['candidate'],ys,strict=True)]
    results={}
    for name,rows in panels.items():
        q=margin(panels,name);results[name]={}
        for cap in CAPS:
            arms={}
            for arm,buffer,policy in [('point_boundary',0,'boundary'),('margin_boundary',q,'boundary'),('margin_unresolved_first',q,'unresolved_first')]:
                chosen=select([p for p,y in rows],cap,buffer,policy)
                arms[arm]=dict(selected=chosen,**evaluate(rows,cap,buffer,chosen))
            results[name][cap]=arms
    totals={arm:{key:sum(c[arm][key] for r in results.values() for c in r.values()) for key in ('measured','automatic_accept','automatic_reject','unresolved','false_accept','false_reject')} for arm in arms}
    out=HERE/'margin-measurement-audit';out.mkdir(exist_ok=True)
    with (out/'outcome.json').open('x') as f:
        json.dump(dict(scope='Consumed-data simulated measurement lookup, four per panel/cap, no new measurements or fits; no independent safety claim.',source_sha256=hashes,implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),results=results,totals=totals),f,indent=2);f.write('\n')
    print(totals)
if __name__=='__main__':run()
