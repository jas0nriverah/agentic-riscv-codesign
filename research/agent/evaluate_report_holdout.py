"""Frozen-query comparison of bounded report-context strategies."""
from hashlib import sha256
import json
from pathlib import Path
from fused_retrieval import FusedIndex
from expand_report_context import expand
from evidence_coverage_eval import coverage
HERE=Path(__file__).resolve().parent

def main():
    raw=(HERE/'report-context-holdout-plan.json').read_bytes();plan=json.loads(raw)
    index=FusedIndex(plan['revision'],depth=plan['depth'],include_nested=True)
    rows=[]
    for query in plan['queries']:
        if not coverage(index.paragraph.passages,query)['complete']:raise ValueError('Unsatisfiable fact rubric: '+query['query'])
        hits=index.search(query['query'],k=plan['limit'])
        expansions={name:expand(hits,plan['revision'],max_reports=plan['max_reports'],max_chars=plan['max_chars'],include_source=include) for name,include in [('links',False),('source_and_links',True)]}
        arms={'search':coverage(hits,query)}
        arms.update({name:coverage(hits+e['reports'],query) for name,e in expansions.items()})
        rows.append(dict(query=query['query'],arms=arms,hits=hits,expansions=expansions))
    summary={arm:dict(complete=sum(r['arms'][arm]['complete'] for r in rows),facts_found=sum(sum(r['arms'][arm]['facts'].values()) for r in rows),facts_required=sum(len(q['facts']) for q in plan['queries']),added_characters=0 if arm=='search' else sum(r['expansions'][arm]['added_characters'] for r in rows)) for arm in ('search','links','source_and_links')}
    result=dict(plan_sha256=sha256(raw).hexdigest(),revision=index.revision,scope=plan['scope'],summary=summary,rows=rows)
    with (HERE/'report-context-holdout-results.json').open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
