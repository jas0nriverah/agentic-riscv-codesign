"""Typed numerical queries over a verified full review; no free-text reasoning."""
import argparse
from copy import deepcopy
import json
from review_model_followups import review

def query(packet,experiment,kind,*,panel=None,group=None,metric=None):
    if packet.get('candidate')!='model_followups' or 'evidence_compaction' in packet:raise ValueError('Full verified model_followups review required')
    if kind not in ('metrics','gate','scope'):raise ValueError('Unknown query kind')
    rows=[e for e in packet['evidence'] if e['experiment']==experiment]
    if not rows:raise ValueError('Unknown experiment')
    if kind!='metrics' and any(x is not None for x in (panel,group,metric)):raise ValueError('Gate/scope require whole-experiment evidence')
    base=dict(experiment=experiment,kind=kind,revision=packet['revision'],execution_allowed=False,authority='derived_from_verified_review')
    if kind=='metrics':
        for key,value in [('panel',panel),('group',group),('metric',metric)]:
            if value is not None:rows=[e for e in rows if e.get(key)==value]
        if not rows:raise ValueError('No matching metric; no fallback')
        return dict(base,records=deepcopy(rows),aggregation='none; repeated seeds and overlapping subgroups remain separate')
    if kind=='scope':
        scopes=sorted({e['generalization_scope'] for e in rows})
        return dict(base,scopes=scopes,independent_validation_established=False if scopes==['consumed_development_only'] else None,evidence_ids=[e['id'] for e in rows])
    if experiment not in packet['experiments']:raise ValueError('No complete gate review for this experiment')
    failures=[e['id'] for e in rows if e['regression']]
    if len(failures)!=packet['experiments'][experiment]['regression_count']:raise ValueError('Gate evidence mismatch')
    return dict(base,passes_recorded_nonregression_checks=not failures,regression_ids=failures,eligible_for_promotion=False,limitation='Passing these recorded checks alone would not establish independent validation or production readiness.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('experiment');p.add_argument('kind',choices=['metrics','gate','scope']);p.add_argument('--panel');p.add_argument('--group');p.add_argument('--metric');a=p.parse_args()
    print(json.dumps(query(review(),a.experiment,a.kind,panel=a.panel,group=a.group,metric=a.metric),indent=2))
