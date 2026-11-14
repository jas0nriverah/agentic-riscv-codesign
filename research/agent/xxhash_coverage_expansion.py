"""Train on consumed xxHash labels; reserve all remaining unmeasured candidates."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import heatshrink_baseline as trial
from prelut_grouped_comparison import PARAMETERS

HERE=Path(__file__).resolve().parent;APP=HERE/'xxhash-application'
OUT=HERE/'xxhash-coverage-expansion';trial.OUT=OUT;trial.WORK=trial.ROOT/'generated/xxhash-coverage-expansion'
SOURCES=['prelut-development-corpus/outcome.json','prelut-fresh-validation/models.joblib','xxhash-application/inventory.json','xxhash-application/coverage.json','xxhash-application/packed-freeze.json','xxhash-application/outcome.json','prelut-positive-comparison/plan.json','prelut-residual-comparison/plan.json','prelut_grouped_comparison.py']

def save(name,value):
    with (OUT/name).open('x') as f:json.dump(value,f,indent=2)

def prepare():
    inv=json.loads((APP/'inventory.json').read_text());training=inv['sample']
    forms=sorted([r['formula'] for r in inv['pool'] if r['normalized_new'] and r['formula'] not in training],key=lambda f:sha256(f.encode()).hexdigest())
    if len(forms)!=16 or set(forms)&set(training):raise ValueError('Reserved sample changed')
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(train_application=training,test=forms,training_rows=80,fits=3,new_labels=16,workers=1,
        sources={s:sha256((HERE/s).read_bytes()).hexdigest() for s in SOURCES},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        selection='All16 remaining normalized-new candidates from previously frozen41-case pool; no selection by prediction or labels.',
        scope='Fresh labels within the same consumed application source, not independent application transfer. Prior sample now training; preserve consumed synthetic regressions.',
        gate='All pooled/root-operation-group/tail/cap errors no worse than original frozen model; inspect earlier synthetic panels. Record unsupported cases separately; no deployment promotion.'))

def predict(model,x):
    forest=model['forest'].predict(x);base=np.maximum(0,model['positive'].predict(x));residual=np.maximum(0,base+model['residual'].predict(x))
    outside=np.any((x<model['low'])|(x>model['high']),axis=1)
    return dict(forest=forest.tolist(),positive=np.where(outside,forest,base).tolist(),residual=np.where(outside,forest,residual).tolist()),outside.tolist()

def freeze():
    plan=json.loads((OUT/'plan.json').read_text())
    for s,h in plan['sources'].items():
        if sha256((HERE/s).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Implementation changed')
    corpus=json.loads((HERE/SOURCES[0]).read_text())['rows'];coverage=json.loads((APP/'coverage.json').read_text());lookup={r['formula']:r['features'] for r in coverage['rows']}
    oldf=json.loads((APP/'packed-freeze.json').read_text());oldo=json.loads((APP/'outcome.json').read_text())
    if oldf['formulas']!=plan['train_application']:raise ValueError('Training identity changed')
    x=np.asarray([r['compact'][:8] for r in corpus]+[lookup[f] for f in oldf['formulas']]);y=np.asarray([r['label'] for r in corpus]+oldo['packed_labels'])
    if len(x)!=80 or set(plan['test'])&{r['formula'] for r in corpus}:raise ValueError('Training overlap')
    forest=ExtraTreesRegressor(**PARAMETERS).fit(x,y)
    positive=make_pipeline(StandardScaler(),Ridge(**json.loads((HERE/'prelut-positive-comparison/plan.json').read_text())['parameters'])).fit(x,y)
    residual=ExtraTreesRegressor(**json.loads((HERE/'prelut-residual-comparison/plan.json').read_text())['parameters']).fit(x,y-np.maximum(0,positive.predict(x)))
    model=dict(forest=forest,positive=positive,residual=residual,low=x.min(0),high=x.max(0));old=joblib.load(HERE/'prelut-fresh-validation/models.joblib')
    joblib.dump(model,OUT/'models.joblib',compress=3)
    q=np.asarray([lookup[f] for f in plan['test']]);candidate,outside=predict(model,q);reference,oldoutside=predict(old,q)
    predictions=dict(control=reference['residual'],expanded_forest=candidate['forest'],expanded_positive=candidate['positive'],expanded_residual=candidate['residual'])
    replay={}
    for name in ['prelut-fresh-validation','prelut-composition-validation']:
        f=json.loads((HERE/name/'packed-freeze.json').read_text());o=json.loads((HERE/name/'outcome.json').read_text());a,flags=predict(model,np.asarray(f['features']))
        replay[name]=dict(formulas=f['formulas'],labels=o['packed_labels'],reference=f['predictions']['supported_residual'],predictions=a,outside_training_range=flags)
    save('consumed-replay.json',replay)
    save('packed-freeze.json',dict(formulas=plan['test'],features=q.tolist(),predictions=predictions,outside_training_range=outside,original_outside_training_range=oldoutside,
        source_sha256={name:sha256((OUT/name).read_bytes()).hexdigest() for name in ['plan.json','models.joblib']}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','measure']);a=p.parse_args();{'prepare':prepare,'freeze':freeze,'measure':trial.measure}[a.stage]()
