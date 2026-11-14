"""Compare a fixed fusion rule on old development and newly authored questions."""
import json
from pathlib import Path
from fused_retrieval import FusedIndex

HERE=Path(__file__).resolve().parent

def run():
    index=FusedIndex('77491c46'); result={}
    for name,path in [('old_development','resource-retrieval-queries.json'),('new_authored','fusion-queries.json')]:
        queries=json.loads((HERE/path).read_text()); arms={}
        for method in ('paragraph','section','fusion'):
            cases=[]
            for q in queries:
                hits=index.search(q['query']) if method=='fusion' else getattr(index,method).search(q['query'],'hybrid',k=3)
                relevant=[i+1 for i,h in enumerate(hits) if h['path']=='research/agent/README.md' and h['heading']==q['heading']]
                cases.append(dict(**q,rank=relevant[0] if relevant else None,hits=hits))
            arms[method]=dict(hit_at_3=sum(c['rank'] is not None for c in cases)/len(cases),mrr_at_3=sum(1/c['rank'] for c in cases if c['rank'])/len(cases),cases=cases)
        result[name]=arms
    return dict(revision=index.revision,rrf_constant=60,candidate_depth=10,scope='Authored development tests; new questions were frozen before this run but authored with knowledge of earlier failure modes. No external benchmark claim.',results=result)

if __name__=='__main__': print(json.dumps(run(),indent=2))
