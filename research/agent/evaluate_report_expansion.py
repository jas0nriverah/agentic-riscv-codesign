"""Retrospective context expansion ablation with a fixed added-character budget."""
import json
from pathlib import Path
from expand_report_context import expand
from evidence_coverage_eval import coverage
HERE=Path(__file__).resolve().parent
plan=json.loads((HERE/'evidence-coverage-plan.json').read_text())
ranked=json.loads((HERE/'evidence-coverage-reranked.json').read_text())
rows=[]
for q,c in zip(plan['queries'],ranked['cases']):
    assert q['query']==c['query']
    extra=expand(c['hits'],ranked['corpus_revision'])
    rows.append(dict(query=q['query'],before=coverage(c['hits'],q),after=coverage(c['hits']+extra['reports'],q),expansion=extra))
result=dict(scope='Retrospective literal evidence-presence check; extra context costs reported, not a ranking gain or semantic entailment proof',rows=rows,complete_before=sum(r['before']['complete'] for r in rows),complete_after=sum(r['after']['complete'] for r in rows),total_added_characters=sum(r['expansion']['added_characters'] for r in rows))
with (HERE/'report-expansion-results.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
