"""Authored retrieval challenge covering recent target shifts and negative results."""
import json
from pathlib import Path
from retrieve import Index
from section_retrieval import SectionIndex

REVISION='77491c46'
HERE=Path(__file__).resolve().parent

def run():
    queries=json.loads((HERE/'resource-retrieval-queries.json').read_text())
    index=Index(include_tables=True,revision=REVISION,include_agent=True)
    output={}
    for method in ('lexical','latent','hybrid'):
        cases=[]
        for q in queries:
            hits=index.search(q['query'],method,k=3)
            relevant=[i+1 for i,h in enumerate(hits) if h['path']=='research/agent/README.md' and h['heading']==q['heading']]
            cases.append(dict(**q,rank=relevant[0] if relevant else None,hits=hits))
        output[method]=dict(hit_at_3=sum(r['rank'] is not None for r in cases)/len(cases),
                            mrr_at_3=sum(1/r['rank'] for r in cases if r['rank'])/len(cases),cases=cases)
    index=SectionIndex(REVISION)
    cases=[]
    for q in queries:
        hits=index.search(q['query'],'hybrid',k=3)
        relevant=[i+1 for i,h in enumerate(hits) if h['path']=='research/agent/README.md' and h['heading']==q['heading']]
        cases.append(dict(**q,rank=relevant[0] if relevant else None,hits=hits))
    output['section_hybrid']=dict(hit_at_3=sum(r['rank'] is not None for r in cases)/len(cases),mrr_at_3=sum(1/r['rank'] for r in cases if r['rank'])/len(cases),cases=cases)
    return dict(revision=index.revision,scope='Eight authored development questions with one designated section each. Alternative relevant passages may exist. No independent retrieval benchmark claim.',results=output)

if __name__=='__main__': print(json.dumps(run(),indent=2))
