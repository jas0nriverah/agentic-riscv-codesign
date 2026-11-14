"""Read-only evidence agent: search context plus identity-bound deterministic review."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from proposal_context import packet
from review_proposal import CUTOFF as LEGACY_CUTOFF
from fused_retrieval import FusedIndex
from candidate_context import linked_reports

CANDIDATES={'model_followups','budget_policy','addition_pipeline','prelut_router','reverse_regime','comparator_coverage','shift_expert','arithmetic_coverage','carry','packed_expansion','width','size','topology','raw'}

def answer(question,candidate,*,depth=40,limit=6,retrieval="hybrid",compact_review=False):
    if candidate not in CANDIDATES: raise ValueError('Explicit known candidate identity required')
    if not isinstance(question,str) or not question.strip(): raise ValueError('Nonempty question required')
    if type(depth) is not int or not 1<=depth<=40: raise ValueError('Depth must be 1..40')
    if type(limit) is not int or not 1<=limit<=6: raise ValueError('Context limit must be 1..6')
    if retrieval not in ('hybrid','hybrid_reports','neural'):raise ValueError('Unknown retrieval mode')
    if retrieval=='neural' and (depth!=40 or limit!=6):raise ValueError('Validated neural mode requires depth40 and limit6')
    if type(compact_review) is not bool:raise ValueError('compact_review must be boolean')
    if compact_review and candidate!='model_followups':raise ValueError('Compact review currently requires model_followups')
    review=packet(candidate,LEGACY_CUTOFF)
    revision=review['revision']
    linked=linked_reports(review) if review.get('evidence') else dict(reports=[],missing_reports=[])
    retrieval_meta=dict(mode=retrieval,include_nested=True)
    report_context=dict(reports=[],added_characters=0)
    if retrieval=='neural':
        from neural_context import rerank
        from expand_report_context import expand
        candidates=FusedIndex(revision,depth=40,include_nested=True).search(question,k=40)
        neural=rerank(question,candidates,revision)
        hits=neural.pop('hits');retrieval_meta.update(neural)
        report_context=expand(hits,revision)
        for i,report in enumerate(report_context['reports']):report['id']=f'L{i+1}'
    else:
        hits=FusedIndex(revision,depth=depth,include_nested=True).search(question,k=limit)
        if retrieval=='hybrid_reports':
            from expand_experiment_sources import expand
            report_context=expand(hits,revision)
            for i,report in enumerate(report_context['reports']):report['id']=f'L{i+1}'
    if compact_review:
        from compact_model_review import compact
        review=compact(review)
    context=[]
    for i,hit in enumerate(hits):
        context.append(dict(id=f'C{i+1}',revision=revision,path=hit['path'],line=hit['line'],heading=hit['heading'],
                            text=hit['text'],sha256=sha256(hit['text'].encode()).hexdigest(),
                            authority='retrieved_context_only',component_ranks=hit['component_ranks']))
    return dict(question=question,candidate=candidate,revision=revision,
                decision=review.get('decision','requires_explicit_review'),
                review=review,context=context,linked_context=linked,retrieval=retrieval_meta,retrieval_report_context=report_context,
                execution=dict(allowed=False,reason='Read-only evidence retrieval and review; no generated proposal is executed'),
                limitations=['Retrieval is fallible and context may be irrelevant.','A deterministic review decision is not a statistical safety certification.','Candidate identity is explicit; natural-language intent routing is unverified.'])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('question'); parser.add_argument('--candidate',required=True,choices=sorted(CANDIDATES))
    parser.add_argument('--depth',type=int,default=40); parser.add_argument('--limit',type=int,default=6)
    parser.add_argument('--retrieval',choices=['hybrid','hybrid_reports','neural'],default='hybrid')
    parser.add_argument('--compact-review',action='store_true',help='Keep every regression; summarize omitted nonregressions (model_followups only)')
    args=parser.parse_args()
    print(json.dumps(answer(args.question,args.candidate,depth=args.depth,limit=args.limit,retrieval=args.retrieval,compact_review=args.compact_review),indent=2))
