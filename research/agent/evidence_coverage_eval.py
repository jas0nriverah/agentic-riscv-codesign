"""Measure literal decision-fact presence separately from expected-source hits."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent

def relevant(hit,query):
    return hit['path'] in query['paths'] or (hit['path']=='research/agent/README.md' and hit['heading'] in query['headings'])

def coverage(hits,query):
    texts=[h['text'] for h in hits if relevant(h,query)]
    text='\n'.join(texts).casefold()
    facts={name:any(phrase.casefold() in text for phrase in options) for name,options in query['facts'].items()}
    return dict(source_hit=bool(texts),facts=facts,complete=all(facts.values()))

def save(name,data):
    with (HERE/name).open('x') as f:json.dump(data,f,indent=2);f.write('\n')

def build():
    from fused_retrieval import FusedIndex
    raw=(HERE/'evidence-coverage-plan.json').read_bytes();plan=json.loads(raw)
    index=FusedIndex(plan['revision'],depth=plan['depth'],include_nested=True)
    cases=[]
    for q in plan['queries']:
        all_facts=coverage(index.paragraph.passages,q)
        if not all_facts['complete']:raise ValueError('Unsatisfiable rubric: '+str(all_facts))
        cases.append(dict(**q,candidates=index.search(q['query'],k=plan['limit'])))
    save('evidence-coverage-candidates.json',dict(revision=index.revision,depth=plan['depth'],limit=plan['limit'],plan_sha256=sha256(raw).hexdigest(),cases=cases))

def score():
    candidate_raw=(HERE/'evidence-coverage-candidates.json').read_bytes();source=json.loads(candidate_raw)
    neural=json.loads((HERE/'evidence-coverage-reranked.json').read_text())
    if neural['candidate_sha256']!=sha256(candidate_raw).hexdigest():raise ValueError('Candidate pool mismatch')
    rows=[]
    for case,n in zip(source['cases'],neural['cases']):
        if case['query']!=n['query']:raise ValueError('Query alignment mismatch')
        rows.append(dict(query=case['query'],fusion=coverage(case['candidates'][:6],case),reranked=coverage(n['hits'],case),candidate_pool=coverage(case['candidates'],case)))
    result=dict(scope='Literal phrase coverage within relevant sources; not entailment or answer-quality evaluation',rows=rows,summary={arm:dict(source_hits=sum(r[arm]['source_hit'] for r in rows),complete_fact_sets=sum(r[arm]['complete'] for r in rows),facts_found=sum(sum(r[arm]['facts'].values()) for r in rows),facts_required=sum(len(r[arm]['facts']) for r in rows)) for arm in ('fusion','reranked','candidate_pool')})
    save('evidence-coverage-results.json',result);print(json.dumps(result['summary'],indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['build','score']);s=p.parse_args().stage
    {'build':build,'score':score}[s]()
