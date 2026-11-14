"""Read-only evidence agent: search context plus identity-bound deterministic review."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from proposal_context import packet
from review_proposal import CUTOFF as LEGACY_CUTOFF
from fused_retrieval import FusedIndex
from candidate_context import linked_reports

CANDIDATES={'comparator_coverage','shift_expert','arithmetic_coverage','carry','packed_expansion','width','size','topology','raw'}

def answer(question,candidate,*,depth=40,limit=6):
    if candidate not in CANDIDATES: raise ValueError('Explicit known candidate identity required')
    if not isinstance(question,str) or not question.strip(): raise ValueError('Nonempty question required')
    if type(depth) is not int or not 1<=depth<=40: raise ValueError('Depth must be 1..40')
    if type(limit) is not int or not 1<=limit<=6: raise ValueError('Context limit must be 1..6')
    review=packet(candidate,LEGACY_CUTOFF)
    revision=review['revision']
    linked=linked_reports(review) if review.get('evidence') else dict(reports=[],missing_reports=[])
    hits=FusedIndex(revision,depth=depth).search(question,k=limit)
    context=[]
    for i,hit in enumerate(hits):
        context.append(dict(id=f'C{i+1}',revision=revision,path=hit['path'],line=hit['line'],heading=hit['heading'],
                            text=hit['text'],sha256=sha256(hit['text'].encode()).hexdigest(),
                            authority='retrieved_context_only',component_ranks=hit['component_ranks']))
    return dict(question=question,candidate=candidate,revision=revision,
                decision=review.get('decision','requires_explicit_review'),
                review=review,context=context,linked_context=linked,
                execution=dict(allowed=False,reason='Read-only evidence retrieval and review; no generated proposal is executed'),
                limitations=['Retrieval is fallible and context may be irrelevant.','A deterministic review decision is not a statistical safety certification.','Candidate identity is explicit; natural-language intent routing is unverified.'])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('question'); parser.add_argument('--candidate',required=True,choices=sorted(CANDIDATES))
    parser.add_argument('--depth',type=int,default=40); parser.add_argument('--limit',type=int,default=6)
    args=parser.parse_args()
    print(json.dumps(answer(args.question,args.candidate,depth=args.depth,limit=args.limit),indent=2))
