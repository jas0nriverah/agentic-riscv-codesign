"""Three-fold training-only expert comparisons for future gate fitting."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import joblib
import numpy as np
from sklearn.base import clone
from sklearn.ensemble import ExtraTreesRegressor
from lut_semantics import semantic_counts
from addition_bit_features import features
HERE=Path(__file__).resolve().parent;OUT=HERE/'coverage-crossfit'

def fold(formula):return int(sha256(('coverage-crossfit-v1:'+formula).encode()).hexdigest(),16)%3

def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')
def prepare():
    paths=['mapped-training-targets/outcome.json','power-constant-coverage/feature-evidence.zip','power-constant-coverage/packed-freeze.json','power-constant-coverage/outcome.json','power-constant-coverage/audit.json','power-coverage-model/outcome.json','residual-resolution/models.joblib','lut_semantics.py','addition_bit_features.py']
    OUT.mkdir(exist_ok=True);save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),folds=3,max_fits=9,workers=1,new_labels=0,rule='Formula SHA256 assigns all128 training rows to3 folds. Per fold fit fresh positive pipeline on original-cohort training rows only, original residual on those rows, expanded residual on all nonheldout rows. Fixed original hyperparameters. Predict heldout rows once with each expert; record support. No evaluation panel used.',scope='Training-only cross-fit for future routing targets, not independent model validation. Related circuit templates can span folds; no family-generalization claim.'))
def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    rows=[dict(formula=r['formula'],features=r['features'],label=r['packed_cells'],cohort='original') for r in json.loads((HERE/'mapped-training-targets/outcome.json').read_text())['rows']]
    extra=HERE/'power-constant-coverage';forms=json.loads((extra/'packed-freeze.json').read_text())['formulas'];ys=json.loads((extra/'outcome.json').read_text())['packed_labels']
    with ZipFile(extra/'feature-evidence.zip') as z:
        for i,(form,y) in enumerate(zip(forms,ys,strict=True)):rows.append(dict(formula=form,features=semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate']),label=y,cohort='new'))
    if [r['formula'] for r in rows]!=json.loads((HERE/'power-coverage-model/outcome.json').read_text())['training_formulas']:raise ValueError('Training identity mismatch')
    x=np.asarray([r['features'] for r in rows]);y=np.asarray([r['label'] for r in rows]);folds=np.asarray([fold(r['formula']) for r in rows]);base=joblib.load(HERE/'residual-resolution/models.joblib');models={};records=[];splits={}
    for f in range(3):
        test=np.flatnonzero(folds==f);original=np.flatnonzero((folds!=f)&(np.arange(128)<112));expanded=np.flatnonzero(folds!=f)
        linear=clone(base['positive']).fit(x[original],y[original]);residual_target=y-np.maximum(0,linear.predict(x));pair={name:ExtraTreesRegressor(**base['residual'].get_params()).fit(x[idx],residual_target[idx]) for name,idx in [('original',original),('expanded',expanded)]}
        models[str(f)]=dict(positive=linear,**pair);splits[f]=dict(heldout=test.tolist(),original_fit=original.tolist(),expanded_fit=expanded.tolist())
        predicted={name:np.maximum(0,np.maximum(0,linear.predict(x[test]))+m.predict(x[test])) for name,m in pair.items()}
        low=x[original].min(0);high=x[original].max(0)
        for j,i in enumerate(test):
            a=float(predicted['original'][j]);b=float(predicted['expanded'][j]);records.append(dict(index=int(i),fold=f,**rows[i],addition_domain=bool(features(rows[i]['formula'])[0]),within_original_fold_bounds=bool(np.all(x[i]>=low)&np.all(x[i]<=high)),original_prediction=a,expanded_prediction=b,absolute_error_gain=float(abs(a-y[i])-abs(b-y[i]))))
    joblib.dump(models,OUT/'models.joblib',compress=3);loaded=joblib.load(OUT/'models.joblib')
    for r in records:
        m=loaded[str(r['fold'])];v=[r['features']]
        for name in ('original','expanded'):
            p=float(np.maximum(0,np.maximum(0,m['positive'].predict(v))+m[name].predict(v))[0])
            if p!=r[name+'_prediction']:raise ValueError('Saved heldout replay mismatch')
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),fit_count=9,splits=splits,rows=sorted(records,key=lambda r:r['index']),production_promotion=False))
    print('heldout rows',len(records),'addition rows',sum(r['addition_domain'] for r in records),'expanded wins',sum(r['addition_domain'] and r['absolute_error_gain']>0 for r in records))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
