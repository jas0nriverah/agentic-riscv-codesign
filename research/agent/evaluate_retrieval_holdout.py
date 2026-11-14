"""Fixed-query corpus comparison with retained per-query source ranks."""
from hashlib import sha256
import json
from pathlib import Path
from fused_retrieval import FusedIndex
HERE=Path(__file__).resolve().parent

def run():
    raw=(HERE/'retrieval-holdout.json').read_bytes();plan=json.loads(raw);out={}
    for name,expanded in [('current',False),('nested',True)]:
        index=FusedIndex(plan['revision'],depth=plan['depth'],include_nested=expanded)
        rows=[]
        for q in plan['queries']:
            def accepted(hit):return hit['path'] in q['paths'] or (hit['path']=='research/agent/README.md' and hit['heading'] in q['headings'])
            if not any(accepted(p) for p in index.paragraph.passages):raise ValueError('Expected evidence absent from corpus: '+q['query'])
            hits=index.search(q['query'],k=plan['k'])
            rank=next((i for i,h in enumerate(hits,1) if accepted(h)),None)
            rows.append(dict(**q,rank=rank,hits=[dict(path=h['path'],heading=h['heading'],line=h['line']) for h in hits]))
        out[name]=dict(hits_at_6=sum(r['rank'] is not None for r in rows),mrr_at_6=sum(1/r['rank'] for r in rows if r['rank'])/len(rows),queries=rows)
    return dict(plan_sha256=sha256(raw).hexdigest(),revision=plan['revision'],scope=plan['scope'],results=out)

if __name__=='__main__':
    result=run()
    with (HERE/'retrieval-holdout-results.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:{a:b for a,b in v.items() if a!='queries'} for k,v in result['results'].items()},indent=2))
