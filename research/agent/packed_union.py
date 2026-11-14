"""Controlled union of original and targeted packed training populations."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from calibration_gate import ROOT,predict
from resource_evidence import blob

HERE=Path(__file__).resolve().parent

def run(test_formulas=None):
    original=json.loads((ROOT/'results/feature-comparison/rows.json').read_text())
    full=json.loads((HERE/'full-packed/outcome.json').read_text())
    cols=json.loads((ROOT/'results/feature-comparison/columns.json').read_text())
    with np.load(ROOT/'results/feature-comparison/inputs.npz') as data:
        x=data['x'][:,[cols.index(c) for c in predict.runtime.mapping_columns()]]
        assert np.array_equal(data['y'],[r['lut4_count'] for r in original])
    forms=[r['formula'] for r in original]; existing=dict(zip(forms,full['training_labels'])); extra_features={}
    idx=predict.runtime.mapping_indices()
    for source in json.loads(blob('research/agent/carry-baseline.json'))['sources']:
        path=source['path']; rows=json.loads(blob(path+'/candidates.json')); mx=predict.matrix(rows,json.loads(blob(path+'/features.json')))
        extra_features.update({r['formula']:v[idx] for r,v in zip(rows,mx)})
    base=predict.load('base'); extractor=predict.runtime.FeatureExtractor(ROOT/'generated/packed-union/features',frozen_tool=base.frozen_tool)
    compare=json.loads((HERE/'carry-coverage/plan.json').read_text())['train']; cx,_=extractor.matrix([dict(formula=f) for f in compare],workers=1)
    extra_features.update({f:v[idx] for f,v in zip(compare,cx)})
    targets=json.loads((HERE/'packed-baseline/outcome.json').read_text())['training']; added=[]
    for row in targets:
        if row['formula'] in existing:
            assert existing[row['formula']]==row['packed_logic_cells']
        else: added.append(row)
    ax=np.vstack([x,np.array([extra_features[r['formula']] for r in added])]); ay=full['training_labels']+[r['packed_logic_cells'] for r in added]
    models={name:ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(mx,my) for name,mx,my in [('control',x,full['training_labels']),('union',ax,ay)]}
    if test_formulas is not None:
        assert not set(test_formulas)&(set(forms)|{r['formula'] for r in added})
        qx,_=extractor.matrix([dict(formula=f) for f in test_formulas],workers=1)
        predictions={k:m.predict(qx[:,idx]).tolist() for k,m in models.items()}
        predictions['maximum']=np.maximum(predictions['control'],predictions['union']).tolist()
        return dict(formulas=test_formulas,predictions=predictions,training_rows=len(ay))
    panels={}
    for name,previous in full['panels'].items():
        test=previous['formulas']; assert not set(test)&(set(forms)|{r['formula'] for r in added})
        qx,_=extractor.matrix([dict(formula=f) for f in test],workers=1)
        pred={k:m.predict(qx[:,idx]) for k,m in models.items()}
        assert np.array_equal(pred['control'],previous['predictions'])
        if name=='qoi': y=np.array([r['packed_logic_cells'] for r in json.loads((HERE/'qoi-packing/outcome.json').read_text())['rows']])
        else: y=np.array(json.loads((HERE/name/'outcome.json').read_text())['packed_labels'])
        metrics={}
        for arm,p in pred.items():
            e=abs(p-y)
            metrics[arm]=dict(mae=float(e.mean()),worst_under=float(max(0,max(y-p))),worst_over=float(max(0,max(p-y))),caps={c:dict(false_accept=int(sum((p<=c)&(y>c))),false_reject=int(sum((p>c)&(y<=c)))) for c in (32,64,128)})
            if len(y)==16: metrics[arm]['template_mae']=e.reshape(4,4).mean(axis=1).tolist()
        panels[name]=dict(formulas=test,predictions={k:v.tolist() for k,v in pred.items()},metrics=metrics)
    return dict(scope='Retrospective controlled training union on consumed panels; no new independent validation',training_rows=len(ay),added_rows=len(added),added_formulas=[r['formula'] for r in added],control_exact_replay=True,panels=panels,source_hashes={p:sha256((HERE/p).read_bytes()).hexdigest() for p in ('full-packed/outcome.json','packed-baseline/outcome.json')})

if __name__=='__main__': print(json.dumps(run(),indent=2))
