"""Fixed-budget committee disagreement ranking; no calibrated risk claim."""
from hashlib import sha256
import math
from budget_priority import CAPS


def select(candidates,k=4,caps=CAPS):
    if type(k) is not int or not 0<=k<=len(candidates):raise ValueError('Invalid measurement budget')
    if not caps or any(type(c) is not int or c<=0 for c in caps) or len(set(caps))!=len(caps):raise ValueError('Invalid caps')
    seen=set();rows=[];schema=None
    for candidate in candidates:
        if set(candidate)!={'formula','predictions'}:raise ValueError('Only formula and predictions permitted')
        formula=candidate['formula'];pred=candidate['predictions']
        if not isinstance(formula,str) or not formula or formula in seen:raise ValueError('Invalid or duplicate formula')
        if not isinstance(pred,dict) or len(pred)<2 or any(not isinstance(a,str) or not a for a in pred):raise ValueError('At least two named models required')
        if schema is None:schema=set(pred)
        if set(pred)!=schema:raise ValueError('Committee changed')
        if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in pred.values()):raise ValueError('Invalid prediction')
        seen.add(formula);values=list(pred.values())
        disagreements=sum(min(values)<=cap<max(values) for cap in caps)
        distance=min(abs(v-cap) for cap in caps for v in values)
        rows.append(dict(formula=formula,disagreeing_caps=disagreements,spread=max(values)-min(values),nearest_boundary=distance))
    rows.sort(key=lambda r:(-r['disagreeing_caps'],-r['spread'],r['nearest_boundary'],sha256(r['formula'].encode()).hexdigest()))
    return rows[:k]
