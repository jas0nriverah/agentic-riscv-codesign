"""Time-pinned packed-model review with training-role and budget-transition checks."""
from hashlib import sha256
import json
import math
from retrieve import git

CUTOFF='f2ebb0e9f127c1c363987963dee92794c6db87d1'
PANELS={'packed-expansion':'within_template_parameters','packed-structural':'changed_operator_compositions'}

def scores(predictions,labels):
    if len(predictions)!=16 or len(labels)!=16: raise ValueError('Incomplete panel')
    if not all(type(y) is int and y>=0 for y in labels): raise ValueError('Invalid packed label')
    if not all(type(p) in (int,float) and math.isfinite(p) and p>=0 for p in predictions): raise ValueError('Invalid prediction')
    errors=[abs(p-y) for p,y in zip(predictions,labels)]
    result=dict(mae=sum(errors)/16,worst_under=max(0,max(y-p for p,y in zip(predictions,labels))),worst_over=max(0,max(p-y for p,y in zip(predictions,labels))))
    result.update({f'template_{i}_mae':sum(errors[i*4:i*4+4])/4 for i in range(4)})
    for cap in (32,64,128):
        result[f'cap{cap}_false_accept']=sum(p<=cap<y for p,y in zip(predictions,labels))
        result[f'cap{cap}_false_reject']=sum(p>cap>=y for p,y in zip(predictions,labels))
    return result

def review(revision=CUTOFF):
    revision=git('rev-parse',revision).strip()
    def raw(path): return git('show',f'{revision}:research/agent/{path}').encode()
    prior=json.loads(raw('packed-validation/packed-freeze.json'))
    prior_out=json.loads(raw('packed-validation/outcome.json'))
    evidence=[]; transitions=[]
    for panel,kind in PANELS.items():
        fraw=raw(panel+'/packed-freeze.json'); f=json.loads(fraw); o=json.loads(raw(panel+'/outcome.json'))
        if sha256(fraw).hexdigest()!=o['freeze_sha256']: raise ValueError('Prediction freeze hash mismatch')
        if sha256(raw(panel+'/freeze.json')).hexdigest()!=f['carry_freeze_sha256']: raise ValueError('Parent freeze mismatch')
        ex=f['expansion']
        if ex['formulas']!=prior['formulas'] or ex['labels']!=prior_out['packed_labels']: raise ValueError('Consumed training identity mismatch')
        if sha256(raw('packed-validation/outcome.json')).hexdigest()!=ex['source_sha256']: raise ValueError('Training source hash mismatch')
        if set(f['formulas'])&set(ex['formulas']): raise ValueError('Test/training overlap')
        before=scores(f['predictions']['direct'],o['packed_labels']); after=scores(f['predictions']['expanded_direct'],o['packed_labels'])
        for metric in before:
            evidence.append(dict(id=f'P{len(evidence)+1}',panel=panel,generalization_scope=kind,metric=metric,incumbent=before[metric],candidate=after[metric],regression=after[metric]>before[metric]+1e-12,source=f'research/agent/{panel}/outcome.json',target='packed_ICESTORM_LC'))
        for cap in (32,64,128):
            for i,(a,b,y) in enumerate(zip(f['predictions']['direct'],f['predictions']['expanded_direct'],o['packed_labels'])):
                if a>cap>=b and y>cap:
                    transitions.append(dict(panel=panel,cap=cap,formula=f['formulas'][i],incumbent=a,candidate=b,measured=y))
    failed=[r['id'] for r in evidence if r['regression']]
    return dict(candidate='packed_expansion',revision=revision,evidence=evidence,regression_ids=failed,new_false_acceptances=transitions,
                consumed_training_source='research/agent/packed-validation/outcome.json',
                consumed_training_eligible_as_independent_test=False,
                decision='reject_global_replacement' if failed or transitions else 'requires_independent_application_validation',
                interpretation='Review of two synthetic panels. No pooling across generalization scopes. Packed counts do not establish routing, timing or CPU integration.')

if __name__=='__main__': print(json.dumps(review(),indent=2))
