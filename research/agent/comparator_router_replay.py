"""Retrospective replay of one structural expert; no new accuracy claim."""
from hashlib import sha256
import json
from pathlib import Path
from comparator_expert import applies,route
HERE=Path(__file__).resolve().parent

def metrics(pred,y,groups):
    if len(pred)!=len(y) or not y:raise ValueError('Invalid panel lengths')
    e=[abs(a-b) for a,b in zip(pred,y)]
    out=dict(mae=sum(e)/len(e),worst_under=max(0,max(b-a for a,b in zip(pred,y))),worst_over=max(0,max(a-b for a,b in zip(pred,y))))
    if groups:out.update({f'group_{i}_mae':sum(e[i*4:i*4+4])/4 for i in range(4)})
    for c in (32,64,128):out.update({f'cap{c}_false_accept':sum(a<=c<b for a,b in zip(pred,y)),f'cap{c}_false_reject':sum(b<=c<a for a,b in zip(pred,y))})
    return out

def replay():
    folder=HERE/'comparator-refinement'
    panels=json.loads((folder/'consumed-replay.json').read_text())
    raw=(folder/'packed-freeze.json').read_bytes();f=json.loads(raw);o=json.loads((folder/'outcome.json').read_text())
    if sha256(raw).hexdigest()!=o['freeze_sha256']:raise ValueError('Freeze mismatch')
    panels['refinement_consumed']=dict(formulas=f['formulas'],labels=o['packed_labels'],predictions=f['predictions'])
    result={}
    for name,p in panels.items():
        pred=route(p['formulas'],p['predictions']['control'],p['predictions']['coverage'])
        groups=len(pred)==16 and name!='jsmn-transfer'
        arms={a:metrics(seq,p['labels'],groups) for a,seq in dict(**p['predictions'],routed=pred).items()}
        errors=[k for k,v in arms['routed'].items() if v>arms['control'][k]+1e-12]
        result[name]=dict(eligible=sum(applies(f) for f in p['formulas']),total=len(pred),metrics=arms,regressions=errors,predictions=pred)
    return dict(scope='Post-hoc structural rule on consumed panels; outside preservation is mechanical. Reference is the unpromoted1953-row model, not production. No fresh validation or model promotion.',expert_sha256=sha256((HERE/'comparator_expert.py').read_bytes()).hexdigest(),source_sha256={n:sha256((folder/n).read_bytes()).hexdigest() for n in ('consumed-replay.json','packed-freeze.json','outcome.json')},fits=0,new_labels=0,panels=result)

if __name__=='__main__':
    result=replay()
    with (HERE/'comparator-router-replay.json').open('x') as f:json.dump(result,f,indent=2)
    for name,p in result['panels'].items():print(name,p['eligible'],p['metrics']['control']['mae'],p['metrics']['routed']['mae'],p['regressions'])
