"""Bounded corpus-coverage ablation; ranking and query budgets unchanged."""
import json
from pathlib import Path
from fused_retrieval import FusedIndex
HERE=Path(__file__).resolve().parent
REVISION='d3434cf8'
QUERIES=[
 ('Should we promote arithmetic coverage after its lower error, and what still regresses?','research/agent/arithmetic-transfer/README.md'),
 ('Which changed arithmetic composition got worse even though average error fell?','research/agent/arithmetic-transfer/README.md'),
 ('How did adding sixteen measured arithmetic training circuits affect fresh budget errors?','research/agent/arithmetic-packed/README.md'),
 ('Were the template gains checked using predictions committed before measuring new circuits?','research/agent/arithmetic-packed/README.md')]

def run():
    result={}
    for name,expanded in [('current',False),('nested',True)]:
        index=FusedIndex(REVISION,depth=40,include_nested=expanded);paths={p['path'] for p in index.paragraph.passages}
        rows=[]
        for query,expected in QUERIES:
            hits=index.search(query,k=6);found=[h['path'] for h in hits]
            rows.append(dict(query=query,expected=expected,in_corpus=expected in paths,rank=found.index(expected)+1 if expected in found else None,paths=found))
        regression=[]
        for item in json.loads((HERE/'fusion-queries.json').read_text()):
            hits=index.search(item['query'],k=3);heads=[h['heading'] for h in hits]
            regression.append(dict(query=item['query'],expected=item['heading'],rank=heads.index(item['heading'])+1 if item['heading'] in heads else None))
        result[name]=dict(passages=len(index.paragraph.passages),new_queries=rows,legacy_queries=regression,new_hits_at_6=sum(r['rank'] is not None for r in rows),legacy_hits_at_3=sum(r['rank'] is not None for r in regression))
    return dict(revision=REVISION,scope='Four authored diagnostic queries (one previously observed) and six consumed paraphrase checks; not an independent benchmark',ranking='Unchanged TF-IDF/32-component latent hybrid plus RRF, depth40',results=result)

if __name__=='__main__':
    r=run()
    with (HERE/'nested-retrieval-results.json').open('x') as f:json.dump(r,f,indent=2);f.write('\n')
    print(json.dumps({k:{a:b for a,b in v.items() if a not in ('new_queries','legacy_queries')} for k,v in r['results'].items()},indent=2))
