"""Fixed nested-index ablation on recent and historical evidence questions."""
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic
from fused_retrieval import FusedIndex
from evidence_coverage_eval import coverage
HERE=Path(__file__).resolve().parent;OUT=HERE/'addition-retrieval'

def run():
    raw=(OUT/'plan-v2.json').read_bytes();plan=json.loads(raw);results={}
    check_index=FusedIndex(plan['revision'],depth=40,include_nested=True)
    for q in plan['queries']:
        if not coverage(check_index.paragraph.passages,q)['complete']:raise ValueError('Unsatisfiable rubric: '+q['query'])
    for arm,nested in [('current',False),('nested',True)]:
        start=monotonic();index=check_index if nested else FusedIndex(plan['revision'],depth=40,include_nested=False);rows=[]
        for q in plan['queries']:
            if nested and not coverage(index.paragraph.passages,q)['complete']:raise ValueError('Unsatisfiable rubric: '+q['query'])
            hits=index.search(q['query'],k=6)
            rows.append(dict(query=q['query'],cohort=q['cohort'],coverage=coverage(hits,q),hits=hits))
        results[arm]=dict(seconds=monotonic()-start,rows=rows,summary={cohort:dict(complete=sum(r['coverage']['complete'] for r in rows if r['cohort']==cohort),facts_found=sum(sum(r['coverage']['facts'].values()) for r in rows if r['cohort']==cohort)) for cohort in ['recent','historical']})
    with (OUT/'outcome.json').open('x') as f:json.dump(dict(plan_sha256=sha256(raw).hexdigest(),scope=plan['scope'],results=results),f,indent=2);f.write('\n')
    print(json.dumps({a:r['summary'] for a,r in results.items()},indent=2))

if __name__=='__main__':run()
