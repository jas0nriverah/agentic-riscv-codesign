"""Export immutable-revision fusion candidates for isolated neural reranking."""
import argparse
import json
from pathlib import Path
from fused_retrieval import FusedIndex

HERE=Path(__file__).resolve().parent
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--depth',type=int,default=10); parser.add_argument('--limit',type=int,default=20); args=parser.parse_args()
    if args.limit < 1: parser.error('limit must be positive')
    index=FusedIndex('77491c46',depth=args.depth); cases=[]
    for group,name in [('old_development','resource-retrieval-queries.json'),('new_authored','fusion-queries.json')]:
        for q in json.loads((HERE/name).read_text()):
            cases.append(dict(**q,group=group,candidates=index.search(q['query'],k=args.limit)))
    print(json.dumps(dict(revision=index.revision,cases=cases,depth=args.depth,limit=args.limit)))
