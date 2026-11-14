"""Lossless regression subset plus explicit omitted-evidence accounting."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

def compact(review):
    if review.get('candidate')!='model_followups':raise ValueError('Only model_followups has the required regression schema')
    evidence=review['evidence']
    if len({e['id'] for e in evidence})!=len(evidence):raise ValueError('Duplicate evidence IDs')
    if any(type(e.get('regression')) is not bool for e in evidence):raise ValueError('Missing regression flag')
    kept=[e for e in evidence if e['regression']]
    if [e['id'] for e in kept]!=review['regression_ids']:raise ValueError('Regression index mismatch')
    omitted=[e for e in evidence if not e['regression']]
    result=deepcopy(review);result['evidence']=deepcopy(kept)
    result['evidence_compaction']=dict(mode='all_regressions',full_count=len(evidence),retained_count=len(kept),omitted_nonregression_count=len(omitted),omitted_by_experiment=dict(Counter(e['experiment'] for e in omitted)),full_evidence_sha256=sha256(json.dumps(evidence,sort_keys=True,separators=(',',':')).encode()).hexdigest(),limitation='Improved and unchanged metric values are omitted, not independently revalidated by this projection. Use full review for numerical tradeoffs; omission is not proof of equivalence.')
    return result
