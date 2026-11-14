"""Descriptive budget denominators and hypothetical IID binomial uncertainty."""
from hashlib import sha256
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent

def upper_bound(errors,total,delta=0.05):
    if type(errors) is not int or type(total) is not int or not 0<=errors<=total or not 0<delta<1:
        raise ValueError('Invalid binomial counts or confidence level')
    if total==0 or errors==total: return 1.0
    lo,hi=0.0,1.0
    for _ in range(80):
        p=(lo+hi)/2
        cdf=sum(math.comb(total,k)*p**k*(1-p)**(total-k) for k in range(errors+1))
        if cdf>delta: lo=p
        else: hi=p
    return (lo+hi)/2

def audit():
    panels=[]
    for panel in ('carry-routed','carry-qoi'):
        folder=HERE/panel; raw=(folder/'freeze.json').read_bytes()
        freeze=json.loads(raw); outcome=json.loads((folder/'outcome.json').read_text())
        if sha256(raw).hexdigest()!=outcome['freeze_sha256']: raise ValueError('Freeze mismatch')
        labels=outcome.get('labels',outcome.get('rows'))
        measured=[max(r['lut4'],r['carry']) for r in labels]
        estimate=[max(c,l) for c,l in zip(freeze['predictions']['routed'],freeze['lut_predictions'],strict=True)]
        if len(measured)!=len(estimate): raise ValueError('Incomplete outcomes')
        for cap in (32,64,128):
            accepted=sum(p<=cap for p in estimate)
            errors=sum(p<=cap<y for p,y in zip(estimate,measured))
            panels.append(dict(panel=panel,cap=cap,total=len(measured),accepted=accepted,false_accepts=errors,
                               acceptance_rate=accepted/len(measured),
                               empirical_violation_among_accepted=errors/accepted if accepted else None,
                               hypothetical_iid_upper95=upper_bound(errors,accepted),
                               hypothetical_three_cap_bonferroni_upper95=upper_bound(errors,accepted,0.05/3)))
    return dict(status='insufficient_independent_data_for_certification',
                scope='Bounds are hypothetical IID fixed-policy diagnostics. Template-correlated synthetic samples and consumed QOI labels do not meet a fresh independent certification design. Targets are mapped-resource lower bounds, not physical fit.',
                endpoints=panels,zero_error_accepted_sample_requirements=dict(risk_5pct_confidence95=math.ceil(math.log(.05)/math.log(.95)),
                        risk_5pct_confidence95_three_caps=math.ceil(math.log(.05/3)/math.log(.95))))

if __name__=='__main__': print(json.dumps(audit(),indent=2))
