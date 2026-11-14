"""Reconstruct baseline feature support for the consumed AES miss without fitting."""
from hashlib import sha256
import json
from comparator_coverage import ROOT,HERE,predict,blob,np
from application_training_coverage import normalized_shape
OUT=HERE/'aes-feature-diagnosis';WORK=ROOT/'generated/aes-baseline'

def main():
    original=json.loads((ROOT/'results/feature-comparison/rows.json').read_text())
    full=json.loads((HERE/'full-packed/outcome.json').read_text()); cols=json.loads((ROOT/'results/feature-comparison/columns.json').read_text())
    idx=predict.runtime.mapping_indices()
    with np.load(ROOT/'results/feature-comparison/inputs.npz') as data:x=data['x'][:,[cols.index(c) for c in predict.runtime.mapping_columns()]]
    extra={}
    for source in json.loads(blob('research/agent/carry-baseline.json'))['sources']:
        path=source['path']; rows=json.loads(blob(path+'/candidates.json')); mx=predict.matrix(rows,json.loads(blob(path+'/features.json')))
        extra.update({r['formula']:v[idx] for r,v in zip(rows,mx)})
    base=predict.load('base'); extractor=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=base.frozen_tool)
    compare=json.loads((HERE/'carry-coverage/plan.json').read_text())['train']
    cx,_=extractor.matrix([dict(formula=f) for f in compare],workers=1);extra.update({f:v[idx] for f,v in zip(compare,cx)})
    targets=json.loads((HERE/'packed-baseline/outcome.json').read_text())['training']
    x=np.vstack([x,[extra[r['formula']] for r in targets]]); y=full['training_labels']+[r['packed_logic_cells'] for r in targets]
    fitforms={r['formula'] for r in original+targets}; assert len(fitforms)==len(y)==1937
    target='sub(addi(0,-16),in0)'
    q,_=extractor.matrix([dict(formula=target)],workers=1);v=q[0,idx]
    forms=[r['formula'] for r in original+targets]
    std=x.std(axis=0);active=std>0
    distance=np.sqrt(np.mean(((x[:,active]-v[active])/std[active])**2,axis=1))
    ids=np.argsort(distance,kind='stable')[:10]
    exact=np.flatnonzero(np.all(x==v,axis=1)).tolist()
    same=[i for i,f in enumerate(forms) if normalized_shape(f)==normalized_shape(target)]
    result=dict(target=target,baseline_rows=len(forms),features=len(v),varying_features=int(active.sum()),exact_feature_matches=[dict(formula=forms[i],label=y[i]) for i in exact],same_normalized_structure=[dict(formula=forms[i],label=y[i]) for i in same],nearest=[dict(formula=forms[i],label=y[i],standardized_rms_distance=float(distance[i]),differing_features=int(np.sum(x[i]!=v))) for i in ids],target_feature_sha256=sha256(v.tobytes()).hexdigest(),scope='Retrospective consumed AES diagnosis. Distances standardized by training standard deviation; not calibrated uncertainty or a prediction error bound. No fits or new target labels.')
    OUT.mkdir(exist_ok=True)
    with (OUT/'outcome.json').open('x') as f:json.dump(result,f,indent=2)
    np.savez_compressed(OUT/'target-features.npz',x=v)
    with (OUT/'columns.json').open('x') as f:json.dump(list(predict.runtime.mapping_columns()),f)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
