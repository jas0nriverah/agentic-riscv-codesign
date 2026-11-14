"""Post-hoc paired maximum diagnostic for the controlled packed training union."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent

def run():
    raw=(HERE/'packed-union.json').read_bytes(); source=json.loads(raw); panels={}
    for name,row in source['panels'].items():
        if name=='qoi':
            truth=json.loads((HERE/'qoi-packing/outcome.json').read_text())['rows']
            assert row['formulas']==[r['formula'] for r in truth]
            y=np.array([r['packed_logic_cells'] for r in truth])
        else: y=np.array(json.loads((HERE/name/'outcome.json').read_text())['packed_labels'])
        control=np.array(row['predictions']['control']); union=np.array(row['predictions']['union']); maximum=np.maximum(control,union)
        metrics={}
        for arm,p in [('control',control),('union',union),('maximum',maximum)]:
            e=abs(p-y); caps={}
            for cap in (32,64,128):
                fa=(p<=cap)&(y>cap); fr=(p>cap)&(y<=cap)
                caps[cap]=dict(false_accept=int(sum(fa)),false_reject=int(sum(fr)),new_false_accept_indices=np.flatnonzero(fa&~((control<=cap)&(y>cap))).tolist(),new_false_reject_indices=np.flatnonzero(fr&~((control>cap)&(y<=cap))).tolist())
            metrics[arm]=dict(mae=float(e.mean()),worst_under=float(max(0,max(y-p))),worst_over=float(max(0,max(p-y))),caps=caps)
            if len(y)==16: metrics[arm]['template_mae']=e.reshape(4,4).mean(axis=1).tolist()
        assert all(not c['new_false_accept_indices'] for c in metrics['maximum']['caps'].values())
        panels[name]=dict(formulas=row['formulas'],predictions=maximum.tolist(),metrics=metrics)
    return dict(scope='Post-hoc consumed-panel maximum rule; no independent validation or statistical safety claim',source_sha256=sha256(raw).hexdigest(),panels=panels)

if __name__=='__main__': print(json.dumps(run(),indent=2))
