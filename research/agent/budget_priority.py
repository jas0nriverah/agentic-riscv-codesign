"""Label-free fixed-budget measurement priority, not calibrated uncertainty."""
from hashlib import sha256
import math

CAPS=(32,64,128)

def select(candidates,k=4,caps=CAPS):
    if type(k) is not int or not 0<=k<=len(candidates):raise ValueError('Invalid measurement budget')
    if not caps or any(type(c) is not int or c<=0 for c in caps) or len(set(caps))!=len(caps):raise ValueError('Invalid caps')
    seen=set();rows=[]
    for row in candidates:
        if set(row)!={'formula','prediction'}:raise ValueError('Only formula and prediction may enter priority')
        f,p=row['formula'],row['prediction']
        if not isinstance(f,str) or not f or f in seen:raise ValueError('Invalid or duplicate formula')
        if type(p) not in (int,float) or not math.isfinite(p) or p<0:raise ValueError('Invalid prediction')
        seen.add(f)
        distance=min(abs(p-c) for c in caps)
        rows.append(dict(formula=f,prediction=p,distance=distance))
    rows.sort(key=lambda r:(r['distance'],sha256(r['formula'].encode()).hexdigest()))
    return rows[:k]
