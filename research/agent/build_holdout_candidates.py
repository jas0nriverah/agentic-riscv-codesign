"""Export fixed 40-result candidates without using relevance labels for ranking."""
from hashlib import sha256
import json
from pathlib import Path
from fused_retrieval import FusedIndex
HERE=Path(__file__).resolve().parent
raw=(HERE/'retrieval-holdout.json').read_bytes();plan=json.loads(raw)
index=FusedIndex(plan['revision'],depth=40,include_nested=True)
cases=[dict(**q,candidates=index.search(q['query'],k=40)) for q in plan['queries']]
with (HERE/'holdout-rerank-candidates.json').open('x') as f:
    json.dump(dict(revision=index.revision,depth=40,limit=40,plan_sha256=sha256(raw).hexdigest(),cases=cases),f,indent=2);f.write('\n')
