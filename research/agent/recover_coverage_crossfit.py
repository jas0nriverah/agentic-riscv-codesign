"""Recover completed cross-fit after exact batch/single float comparison failed; zero fits."""
import json
from hashlib import sha256
from zipfile import ZipFile
import joblib
import numpy as np
from coverage_crossfit import HERE,OUT,fold,save
from lut_semantics import semantic_counts
from addition_bit_features import features
rows=[dict(formula=r['formula'],features=r['features'],label=r['packed_cells'],cohort='original') for r in json.loads((HERE/'mapped-training-targets/outcome.json').read_text())['rows']]
extra=HERE/'power-constant-coverage';forms=json.loads((extra/'packed-freeze.json').read_text())['formulas'];ys=json.loads((extra/'outcome.json').read_text())['packed_labels']
with ZipFile(extra/'feature-evidence.zip') as z:
    for i,(f,y) in enumerate(zip(forms,ys,strict=True)):rows.append(dict(formula=f,features=semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate']),label=y,cohort='new'))
plan=json.loads((OUT/'plan.json').read_text())
for p,h in plan['source_sha256'].items():
    if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
x=np.asarray([r['features'] for r in rows]);folds=np.asarray([fold(r['formula']) for r in rows]);models=joblib.load(OUT/'models.joblib');records=[];splits={};delta=0
for f in range(3):
    test=np.flatnonzero(folds==f);original=np.flatnonzero((folds!=f)&(np.arange(128)<112));expanded=np.flatnonzero(folds!=f);m=models[str(f)]
    splits[f]=dict(heldout=test.tolist(),original_fit=original.tolist(),expanded_fit=expanded.tolist());low=x[original].min(0);high=x[original].max(0)
    predictions={n:np.maximum(0,np.maximum(0,m['positive'].predict(x[test]))+m[n].predict(x[test])) for n in ('original','expanded')}
    for j,i in enumerate(test):
        for n in predictions:
            single=float(np.maximum(0,np.maximum(0,m['positive'].predict([x[i]]))+m[n].predict([x[i]]))[0]);delta=max(delta,abs(single-predictions[n][j]))
        a=float(predictions['original'][j]);b=float(predictions['expanded'][j]);records.append(dict(index=int(i),fold=f,**rows[i],addition_domain=bool(features(rows[i]['formula'])[0]),within_original_fold_bounds=bool(np.all(x[i]>=low)&np.all(x[i]<=high)),original_prediction=a,expanded_prediction=b,absolute_error_gain=abs(a-rows[i]['label'])-abs(b-rows[i]['label'])))
if delta>1e-12:raise ValueError('Numerical replay tolerance exceeded')
save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),fit_count=9,recovery_fits=0,max_batch_single_difference=delta,replay_absolute_tolerance=1e-12,splits=splits,rows=sorted(records,key=lambda r:r['index']),production_promotion=False))
print('rows',len(records),'addition rows',sum(r['addition_domain'] for r in records),'expanded wins',sum(r['addition_domain'] and r['absolute_error_gain']>0 for r in records),'max numeric difference',delta)
