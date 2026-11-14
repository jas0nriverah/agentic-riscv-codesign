"""Fixed search/rerank plus report-links comparison on frozen fresh queries."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from evidence_coverage_eval import coverage
from expand_report_context import expand
HERE=Path(__file__).resolve().parent

def save(name,value):
    with (HERE/name).open('x') as f:json.dump(value,f,indent=2)

def build():
    from fused_retrieval import FusedIndex
    raw=(HERE/'rerank-validation-plan.json').read_bytes();plan=json.loads(raw)
    index=FusedIndex(plan['revision'],depth=plan['depth'],include_nested=True)
    cases=[]
    for q in plan['queries']:
        if not coverage(index.paragraph.passages,q)['complete']:raise ValueError('Unsatisfiable fact rubric: '+q['query'])
        cases.append(dict(**q,candidates=index.search(q['query'],k=plan['limit'])))
    save('rerank-validation-candidates.json',dict(revision=index.revision,depth=plan['depth'],limit=plan['limit'],plan_sha256=sha256(raw).hexdigest(),cases=cases))

def score():
    raw=(HERE/'rerank-validation-candidates.json').read_bytes();source=json.loads(raw)
    planraw=(HERE/'rerank-validation-plan.json').read_bytes();plan=json.loads(planraw)
    ranked=json.loads((HERE/'rerank-validation-neural.json').read_text())
    if source['plan_sha256']!=sha256(planraw).hexdigest() or ranked['candidate_sha256']!=sha256(raw).hexdigest():raise ValueError('Evidence identity mismatch')
    rows=[]
    for q,n in zip(source['cases'],ranked['cases'],strict=True):
        if q['query']!=n['query']:raise ValueError('Query mismatch')
        variants={'hybrid':q['candidates'][:plan['top_k']],'neural':n['hits']}
        arms={};expansions={}
        for arm,hits in variants.items():
            expansions[arm]=expand(hits,source['revision'],max_reports=plan['max_reports'],max_chars=plan['max_chars'])
            arms[arm]=coverage(hits,q)
            arms[arm+'_linked']=coverage(hits+expansions[arm]['reports'],q)
        rows.append(dict(query=q['query'],arms=arms,expansions=expansions,candidate_ceiling=coverage(q['candidates'],q)))
    summary={arm:dict(complete=sum(r['arms'][arm]['complete'] for r in rows),facts=sum(sum(r['arms'][arm]['facts'].values()) for r in rows)) for arm in ('hybrid','hybrid_linked','neural','neural_linked')}
    regressions=[r['query'] for r in rows if r['arms']['hybrid_linked']['complete'] and not r['arms']['neural_linked']['complete']]
    result=dict(scope=plan['scope'],rows=rows,summary=summary,query_regressions=regressions,pairs=ranked['pairs'],elapsed_seconds=ranked['elapsed_seconds'],added_characters={a:sum(r['expansions'][a]['added_characters'] for r in rows) for a in ('hybrid','neural')})
    save('rerank-validation-results.json',result);print(json.dumps({k:v for k,v in result.items() if k not in ('rows','scope')},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['build','score']);a=p.parse_args()
    {'build':build,'score':score}[a.stage]()
