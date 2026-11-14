"""Recompute pinned carry evidence and expose all regressions to the proposal loop."""
from hashlib import sha256
import json
import math
from retrieve import git

CUTOFF=git('rev-parse','f5e46592').strip()

def metrics(freeze,outcome,arm):
    p=freeze['predictions'][arm]; labels=outcome['labels']; lut=freeze['lut_predictions']
    if len(p)!=16 or len(labels)!=16 or len(lut)!=16:
        raise ValueError('Expected complete 16-circuit panel')
    if not all(math.isfinite(v) and v>=0 for v in p+lut):
        raise ValueError('Invalid prediction')
    if not all(type(r[k]) is int and r[k]>=0 for r in labels for k in ('lut4','carry')):
        raise ValueError('Invalid resource label')
    error=[abs(v-r['carry']) for v,r in zip(p,labels)]
    result={'carry_mae':sum(error)/16,'worst_under':max(0,max(r['carry']-v for v,r in zip(p,labels)))}
    result.update({f'template_{i}_mae':sum(error[4*i:4*i+4])/4 for i in range(4)})
    for cap in (32,64,128):
        actual=[max(r.values()) for r in labels]; estimate=[max(a,b) for a,b in zip(p,lut)]
        result[f'cap{cap}_false_accept']=sum(a<=cap<b for a,b in zip(estimate,actual))
        result[f'cap{cap}_false_reject']=sum(a>cap>=b for a,b in zip(estimate,actual))
    return result

def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip(); evidence=[]
    for panel in ('carry-coverage','carry-transfer'):
        prefix='research/agent/'+panel
        def raw(name): return git('show',f'{revision}:{prefix}/{name}').encode()
        fraw=raw('freeze.json'); freeze=json.loads(fraw); outcome=json.loads(raw('outcome.json'))
        if sha256(fraw).hexdigest()!=outcome['freeze_sha256']: raise ValueError('Freeze hash mismatch')
        for name,key in [('plan.json','plan_sha256'),('train.json','train_sha256')]:
            if sha256(raw(name)).hexdigest()!=freeze[key]: raise ValueError('Input hash mismatch')
        before=metrics(freeze,outcome,'control'); after=metrics(freeze,outcome,'coverage')
        for metric in before:
            evidence.append(dict(id=f'E{len(evidence)+1}',scope=panel,metric=metric,unit='carry_cells' if 'mae' in metric or metric=='worst_under' else 'circuit_count',
                                 incumbent=before[metric],candidate=after[metric],regression=after[metric]>before[metric]+1e-12,
                                 path=prefix+'/outcome.json',inputs=[prefix+'/freeze.json',prefix+'/outcome.json']))
    failures=[r['id'] for r in evidence if r['regression']]
    return dict(candidate='carry',revision=revision,evidence=evidence,regression_ids=failures,
                decision='hold_for_regression' if failures else 'requires_application_and_physical_validation',
                scope='Two sequential related synthetic panels, mapped-resource lower bounds; no packed-area or timing evidence')

if __name__=='__main__': print(json.dumps(review(),indent=2))
