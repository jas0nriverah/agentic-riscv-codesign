"""A decision policy: defer conflicting model budget classifications to measurement."""
import json
from hashlib import sha256
import math
from pathlib import Path
HERE=Path(__file__).resolve().parent
CAPS=(32,64,128)

def decision(incumbent,candidate,caps=CAPS):
    if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in (incumbent,candidate)):raise ValueError('Finite nonnegative predictions required')
    if not caps or any(type(c) is not int or c<=0 for c in caps):raise ValueError('Positive integer caps required')
    conflicts=[c for c in caps if (incumbent<=c)!=(candidate<=c)]
    if conflicts:return dict(status='needs_measurement',conflicting_caps=conflicts,accepted_caps=None)
    return dict(status='model_agreement',conflicting_caps=[],accepted_caps={c:candidate<=c for c in caps})

def replay():
    root=HERE/'acquisition-comparison'
    panels=json.loads((root/'consumed-replay.json').read_text())
    f=json.loads((root/'packed-freeze.json').read_text());o=json.loads((root/'outcome.json').read_text())
    panels['reserved_validation']=dict(formulas=f['formulas'],labels=o['packed_labels'],predictions=f['predictions'])
    result={}
    for name,p in panels.items():
        arms={}
        for arm in ('active','random'):
            rows=[];counts={c:dict(coverage_false_accept=0,coverage_false_reject=0,candidate_false_accept=0,candidate_false_reject=0,agreement_false_accept=0,agreement_false_reject=0,automatic_accepts=0,automatic_rejects=0) for c in CAPS}
            for formula,y,a,b in zip(p['formulas'],p['labels'],p['predictions']['coverage'],p['predictions'][arm]):
                d=decision(a,b)
                rows.append(dict(formula=formula,measured=y,incumbent=a,candidate=b,**d))
                for c in CAPS:
                    counts[c]['coverage_false_accept']+=int(a<=c<y);counts[c]['coverage_false_reject']+=int(y<=c<a)
                    counts[c]['candidate_false_accept']+=int(b<=c<y);counts[c]['candidate_false_reject']+=int(y<=c<b)
                    if d['status']=='model_agreement':
                        counts[c]['automatic_accepts']+=int(b<=c);counts[c]['automatic_rejects']+=int(b>c)
                        counts[c]['agreement_false_accept']+=int(b<=c<y);counts[c]['agreement_false_reject']+=int(y<=c<b)
            for values in counts.values():
                assert values['agreement_false_accept']<=values['coverage_false_accept']
                assert values['agreement_false_reject']<=values['coverage_false_reject']
            arms[arm]=dict(total=len(rows),deferred=sum(r['status']=='needs_measurement' for r in rows),counts=counts,rows=rows)
        result[name]=arms
    return dict(source_sha256={n:sha256((root/n).read_bytes()).hexdigest() for n in ('consumed-replay.json','packed-freeze.json','outcome.json')},scope='Retrospective decision-policy replay; deferred cases require real synthesis in deployment and are not model predictions',policy='Any cap classification disagreement defers the entire circuit; no fitted margin',limitation='Agreement can still be wrong. Nonincrease in automatic error counts follows mechanically by abstaining; it is not better predictive accuracy or a risk-rate guarantee.',panels=result)

if __name__=='__main__':
    with (HERE/'budget-disagreement.json').open('x') as f:json.dump(replay(),f,indent=2);f.write('\n')
