"""Retrospective fixed-depth diagnosis of missed report-context questions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from evidence_coverage_eval import coverage
from expand_report_context import expand
HERE=Path(__file__).resolve().parent

def build():
    from fused_retrieval import FusedIndex
    plan=json.loads((HERE/'report-context-holdout-plan.json').read_text())
    index=FusedIndex(plan['revision'],depth=40,include_nested=True)
    cases=[]
    for q in plan['queries']:
        candidates=index.search(q['query'],k=40)
        cases.append(dict(**q,candidates=candidates,coverage_ceiling=coverage(candidates,q)))
    with (HERE/'report-rerank-candidates.json').open('x') as f:
        json.dump(dict(revision=index.revision,depth=40,limit=40,cases=cases,scope='Consumed query diagnostic; fixed320-pair maximum,2 CPU threads; no tuning or new evaluation claim'),f,indent=2)
    print('Candidate complete fact sets:',sum(c['coverage_ceiling']['complete'] for c in cases))

def score():
    raw=(HERE/'report-rerank-candidates.json').read_bytes();source=json.loads(raw)
    ranked=json.loads((HERE/'report-rerank-results.json').read_text())
    if ranked['candidate_sha256']!=sha256(raw).hexdigest():raise ValueError('Candidate identity mismatch')
    rows=[]
    for q,c in zip(source['cases'],ranked['cases'],strict=True):
        if q['query']!=c['query']:raise ValueError('Query identity mismatch')
        links=expand(c['hits'],source['revision'])
        rows.append(dict(query=q['query'],candidate_ceiling=q['coverage_ceiling'],reranked=coverage(c['hits'],q),linked=coverage(c['hits']+links['reports'],q),expansion=links))
    result=dict(scope='Retrospective diagnostic on consumed authored queries, not independent retrieval improvement',rows=rows,summary={arm:dict(complete=sum(r[arm]['complete'] for r in rows),facts=sum(sum(r[arm]['facts'].values()) for r in rows)) for arm in ('candidate_ceiling','reranked','linked')})
    with (HERE/'report-rerank-coverage.json').open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(result['summary'],indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['build','score']);a=p.parse_args()
    {'build':build,'score':score}[a.stage]()
