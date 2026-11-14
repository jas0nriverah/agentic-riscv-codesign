"""Nine-fit paired-seed development experiment, with zero-information control."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from addition_bit_features import features
from lut_semantics import semantic_counts
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent;OUT=HERE/'paired-feature-seeds'
SEEDS=(2026111501,2026111502,2026111503)
ARMS=('counts','zeros','bits')

def vector(v,form,arm):return v+([] if arm=='counts' else [0]*5 if arm=='zeros' else features(form))
def save(name,obj):
    with (OUT/name).open('x') as f:json.dump(obj,f,indent=2);f.write('\n')
def prepare():
    old=json.loads((HERE/'residual-resolution/outcome.json').read_text())
    paths=['residual-resolution/outcome.json','residual-resolution/models.joblib','extreme-add-model/outcome.json','lut-semantic-diagnosis/outcome.json','extreme-add-coverage/packed-freeze.json','extreme-add-coverage/outcome.json','extreme-add-coverage/feature-evidence.zip','addition_bit_features.py','lut_semantics.py','prelut_learned_router.py']
    paths.extend(f'{p}/{n}.json' for p in old['results'] for n in ('packed-freeze','outcome'))
    OUT.mkdir(exist_ok=True)
    save('plan.json',dict(seeds=SEEDS,arms=ARMS,max_fits=9,workers=1,new_labels=0,source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),scope='Consumed development panels. Fixed linear base,112 training rows,64-tree residual hyperparameters. Compare all paired seeds; no best-seed selection, promotion or significance claim.'))
def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    rows=[r for r in json.loads((HERE/'lut-semantic-diagnosis/outcome.json').read_text())['rows'] if r['role']=='training']
    f=json.loads((HERE/'extreme-add-coverage/packed-freeze.json').read_text());ys=json.loads((HERE/'extreme-add-coverage/outcome.json').read_text())['packed_labels']
    with ZipFile(HERE/'extreme-add-coverage/feature-evidence.zip') as z:
        for i,(form,y) in enumerate(zip(f['formulas'],ys,strict=True)):rows.append(dict(formula=form,label=y,semantic=semantic_counts(json.loads(z.read(f'{i}/gates.json'))['modules']['candidate'])))
    prior=json.loads((HERE/'extreme-add-model/outcome.json').read_text());old=json.loads((HERE/'residual-resolution/outcome.json').read_text())
    if [r['formula'] for r in rows]!=prior['training_formulas']:raise ValueError('Training identity changed')
    base=joblib.load(HERE/'residual-resolution/models.joblib');x=[r['semantic'] for r in rows];target=np.asarray([r['label'] for r in rows])-np.maximum(0,base['positive'].predict(x))
    models={};results={}
    for seed in SEEDS:
        results[seed]={}
        for arm in ARMS:
            aug=[vector(r['semantic'],r['formula'],arm) for r in rows];params=base['residual'].get_params();params['random_state']=seed
            model=ExtraTreesRegressor(**params).fit(aug,target);models[f'{seed}/{arm}']=model;panels={}
            for panel,r in old['results'].items():
                f=json.loads((HERE/panel/'packed-freeze.json').read_text());ys=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];vs=prior['results'][panel]['semantic_features']
                if set(f['formulas'])&set(prior['training_formulas']):raise ValueError('Training overlap')
                seq=deepcopy(r['responses']['candidate'])
                for row,form,v in zip(seq,f['formulas'],vs,strict=True):
                    if row['status']=='estimate_only' and features(form)[0]:
                        p=max(0,float(max(0,base['positive'].predict([v])[0])+model.predict([vector(v,form,arm)])[0]))
                        row.update(predicted_cells=p,estimated_within_budget=p<=row['cap'])
                panels[panel]=dict(responses=seq,overall=score(seq,ys),groups={name:score([seq[i] for i in g['indices']],[ys[i] for i in g['indices']]) for name,g in r['comparisons'].items()})
            results[seed][arm]=panels
    joblib.dump(models,OUT/'models.joblib',compress=3)
    reloaded=joblib.load(OUT/'models.joblib')
    for key,model in models.items():
        arm=key.split('/')[1];aug=[vector(r['semantic'],r['formula'],arm) for r in rows]
        if not np.array_equal(model.predict(aug),reloaded[key].predict(aug)):raise ValueError('Replay mismatch')
    summary={}
    for panel in old['results']:
        summary[panel]={arm:dict(mae=[results[s][arm][panel]['overall']['metrics']['mae'] for s in SEEDS],cap64_false_accept=[results[s][arm][panel]['overall']['metrics']['cap64_false_accept'] for s in SEEDS]) for arm in ARMS}
        print(panel,{a:round(float(np.mean(v['mae'])),6) for a,v in summary[panel].items()},{a:v['cap64_false_accept'] for a,v in summary[panel].items()})
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'models.joblib').read_bytes()).hexdigest(),fit_count=9,results=results,summary=summary,production_promotion=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
