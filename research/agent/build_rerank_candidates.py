"""Export immutable-revision fusion candidates for isolated neural reranking."""
import json
from pathlib import Path
from fused_retrieval import FusedIndex

HERE=Path(__file__).resolve().parent
if __name__=='__main__':
    index=FusedIndex('77491c46'); cases=[]
    for group,name in [('old_development','resource-retrieval-queries.json'),('new_authored','fusion-queries.json')]:
        for q in json.loads((HERE/name).read_text()):
            cases.append(dict(**q,group=group,candidates=index.search(q['query'],k=20)))
    print(json.dumps(dict(revision=index.revision,cases=cases)))
