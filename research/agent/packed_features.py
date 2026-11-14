"""Two fixed fits: selected versus full features for the same packed-area target."""
from hashlib import sha256
import json
from pathlib import Path
import time
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from calibration_gate import ROOT, predict
from resource_evidence import blob

HERE = Path(__file__).resolve().parent

def run():
    started = time.monotonic()
    full = json.loads((HERE/'full-packed/outcome.json').read_text())
    prior = json.loads((HERE/'packed-union.json').read_text())
    rows = json.loads((ROOT/'results/feature-comparison/rows.json').read_text())
    columns = json.loads((ROOT/'results/feature-comparison/columns.json').read_text())
    runtime_columns = list(predict.runtime.columns())
    assert len(columns) == len(set(columns)) == len(runtime_columns) == 336
    with np.load(ROOT/'results/feature-comparison/inputs.npz') as data:
        x = data['x'][:, [columns.index(c) for c in runtime_columns]]
        assert np.array_equal(data['y'], [r['lut4_count'] for r in rows])
    forms = [r['formula'] for r in rows]
    extra = {}
    for source in json.loads(blob('research/agent/carry-baseline.json'))['sources']:
        path = source['path']
        candidates = json.loads(blob(path+'/candidates.json'))
        mx = predict.matrix(candidates, json.loads(blob(path+'/features.json')))
        extra.update({r['formula']:v for r,v in zip(candidates,mx)})
    base = predict.load('base')
    extractor = predict.runtime.FeatureExtractor(ROOT/'generated/packed-union/features', frozen_tool=base.frozen_tool)
    compare = json.loads((HERE/'carry-coverage/plan.json').read_text())['train']
    cx,_ = extractor.matrix([dict(formula=f) for f in compare],workers=1)
    extra.update(dict(zip(compare,cx)))
    targets = json.loads((HERE/'packed-baseline/outcome.json').read_text())['training']
    assert not set(forms)&{r['formula'] for r in targets}
    x = np.vstack([x, [extra[r['formula']] for r in targets]])
    y = np.array(full['training_labels']+[r['packed_logic_cells'] for r in targets])
    forms += [r['formula'] for r in targets]
    assert len(forms) == len(set(forms)) == len(y) == 1937
    indices = {'selected':predict.runtime.mapping_indices(), 'full':np.arange(336)}
    models = {arm:ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(x[:,idx],y) for arm,idx in indices.items()}
    panels = {}
    for name in list(full['panels'])+['maximum-validation']:
        if name == 'maximum-validation':
            previous = json.loads((HERE/name/'packed-freeze.json').read_text())
            test = previous['formulas']
            expected = previous['predictions']['union']
        else:
            test = prior['panels'][name]['formulas']
            expected = prior['panels'][name]['predictions']['union']
        assert not set(test)&set(forms)
        if name == 'qoi':
            truth = np.array([r['packed_logic_cells'] for r in json.loads((HERE/'qoi-packing/outcome.json').read_text())['rows']])
        else:
            truth = np.array(json.loads((HERE/name/'outcome.json').read_text())['packed_labels'])
        qx,_ = extractor.matrix([dict(formula=f) for f in test],workers=1)
        predictions = {arm:model.predict(qx[:,indices[arm]]) for arm,model in models.items()}
        assert np.array_equal(predictions['selected'],expected), name
        metrics = {}
        for arm,p in predictions.items():
            error = abs(p-truth)
            metrics[arm] = dict(mae=float(error.mean()),worst_under=float(max(0,max(truth-p))),worst_over=float(max(0,max(p-truth))),caps={cap:dict(false_accept=int(sum((p<=cap)&(truth>cap))),false_reject=int(sum((p>cap)&(truth<=cap)))) for cap in (32,64,128)})
            if len(truth)==16: metrics[arm]['template_mae'] = error.reshape(4,4).mean(axis=1).tolist()
        panels[name] = dict(formulas=test,labels=truth.tolist(),predictions={k:v.tolist() for k,v in predictions.items()},metrics=metrics)
    sources = ['packed-union.json','full-packed/outcome.json','packed-baseline/outcome.json','maximum-validation/packed-freeze.json','maximum-validation/outcome.json']
    return dict(scope='Retrospective feature ablation on consumed panels; no independent validation or promotion',training_rows=len(y),feature_counts={k:len(v) for k,v in indices.items()},fits=2,workers=1,parameters=predict.runtime.FIXED_PARAMETERS,selected_exact_replay=True,elapsed_seconds=time.monotonic()-started,panels=panels,source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in sources})

if __name__ == '__main__':
    out = HERE/'packed-features.json'
    if out.exists(): raise FileExistsError('Preserve completed experiment')
    result = run()
    with out.open('x') as f: json.dump(result,f,indent=2); f.write('\n')
    print(json.dumps({k:v['metrics'] for k,v in result['panels'].items()},indent=2))
