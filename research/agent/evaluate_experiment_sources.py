from hashlib import sha256
import json
from pathlib import Path
from fused_retrieval import FusedIndex
from evidence_coverage_eval import coverage
from expand_experiment_sources import expand
from expand_report_context import expand as old_expand
HERE=Path(__file__).resolve().parent;OUT=HERE/'experiment-source-expansion'

def run():
    raw=(OUT/'plan.json').read_bytes();plan=json.loads(raw);index=FusedIndex(plan['revision'],depth=40,include_nested=True)
    for q in plan['queries']:
        if not coverage(index.paragraph.passages,q)['complete']:raise ValueError('Unsatisfiable rubric: '+q['query'])
    rows=[]
    for q in plan['queries']:
        hits=index.search(q['query'],k=6)
        expansions={'source_and_links':old_expand(hits,plan['revision'],include_source=True),'experiment_sources':expand(hits,plan['revision'])}
        arms={'search':coverage(hits,q)}
        arms.update({k:coverage(hits+e['reports'],q) for k,e in expansions.items()})
        rows.append(dict(query=q['query'],cohort=q['cohort'],arms=arms,hits=hits,expansions=expansions))
    summary={c:{a:dict(complete=sum(r['arms'][a]['complete'] for r in rows if r['cohort']==c),facts=sum(sum(r['arms'][a]['facts'].values()) for r in rows if r['cohort']==c),added_characters=sum(r['expansions'][a]['added_characters'] for r in rows if r['cohort']==c) if a!='search' else 0) for a in ['search','source_and_links','experiment_sources']} for c in ['new','consumed']}
    with (OUT/'outcome.json').open('x') as f:json.dump(dict(plan_sha256=sha256(raw).hexdigest(),summary=summary,rows=rows),f,indent=2);f.write('\n')
    print(json.dumps(summary,indent=2))

if __name__=='__main__':run()
