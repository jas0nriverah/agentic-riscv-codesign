"""One depth2 gate fit on training-only heldout expert error differences."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import joblib
from sklearn.tree import DecisionTreeRegressor,export_text
from addition_bit_features import features
from prelut_learned_router import score
HERE=Path(__file__).resolve().parent;OUT=HERE/'structural-coverage-gate'

def save(n,v):
    with (OUT/n).open('x') as f:json.dump(v,f,indent=2);f.write('\n')
def prepare():
    paths=['coverage-crossfit/outcome.json','power-coverage-model/outcome.json','extreme-add-model/outcome.json','residual-resolution/outcome.json','addition_bit_features.py','prelut_learned_router.py']
    panels=json.loads((HERE/'power-coverage-model/outcome.json').read_text())['results'];paths.extend(f'{p}/{n}.json' for p in panels for n in ('outcome','packed-freeze'))
    OUT.mkdir(exist_ok=True);save('plan.json',dict(source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in paths},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),parameters=dict(max_depth=2,min_samples_leaf=8,random_state=2026111504),fits=1,new_labels=0,rule='Train on addition-domain crossfit rows within original-fold bounds. Eight semantic features plus five label-free domain/constant-bit/shift descriptors for routing only; target original absolute error minus expanded absolute error. Select expanded iff predicted gain>0. Ties and unsupported cases preserve original. No evaluation-label selection or depth tuning.',scope='Consumed-panel development evaluation, no independent or calibrated safety claim.'))
def run():
    plan=json.loads((OUT/'plan.json').read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest()!=plan['implementation_sha256']:raise ValueError('Driver changed')
    for p,h in plan['source_sha256'].items():
        if sha256((HERE/p).read_bytes()).hexdigest()!=h:raise ValueError('Source changed')
    rows=[r for r in json.loads((HERE/'coverage-crossfit/outcome.json').read_text())['rows'] if r['addition_domain'] and r['within_original_fold_bounds']]
    tree=DecisionTreeRegressor(**plan['parameters']).fit([r['features']+features(r['formula']) for r in rows],[r['absolute_error_gain'] for r in rows]);joblib.dump(tree,OUT/'gate.joblib');saved=joblib.load(OUT/'gate.joblib')
    prior=json.loads((HERE/'power-coverage-model/outcome.json').read_text());vectors=json.loads((HERE/'extreme-add-model/outcome.json').read_text());groups_source=json.loads((HERE/'residual-resolution/outcome.json').read_text());results={};failures=[]
    for panel,r in prior['results'].items():
        ys=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];forms=json.loads((HERE/panel/'packed-freeze.json').read_text())['formulas'];vs=[v+features(f) for v,f in zip(vectors['results'][panel]['semantic_features'],forms,strict=True)]
        if set(forms)&{r['formula'] for r in rows}:raise ValueError('Gate training overlap')
        gains=saved.predict(vs).tolist()
        if gains!=tree.predict(vs).tolist():raise ValueError('Saved gate replay mismatch')
        reference=r['responses']['reference'];expanded=r['responses']['candidate'];selected=[a['status']=='estimate_only' and bool(features(f)[0]) and gain>0 for a,f,gain in zip(reference,forms,gains,strict=True)];seq=[b if yes else a for a,b,yes in zip(reference,expanded,selected,strict=True)];groups={};bad=[]
        for name,g in groups_source['results'][panel]['comparisons'].items():
            idx=g['indices'];m={arm:score([v[i] for i in idx],[ys[i] for i in idx]) for arm,v in [('reference',reference),('candidate',seq)]};groups[name]=m;bad.extend(f'{name}:{k}' for k,v in m['reference']['metrics'].items() if m['candidate']['metrics'][k]>v+1e-12)
        results[panel]=dict(responses=seq,predicted_gains=gains,selected_expanded=selected,groups=groups,regressions=bad);failures.extend(f'{panel}:{v}' for v in bad);print(panel,score(reference,ys)['metrics']['mae'],score(seq,ys)['metrics']['mae'],sum(selected),bad)
    save('outcome.json',dict(plan_sha256=sha256((OUT/'plan.json').read_bytes()).hexdigest(),model_sha256=sha256((OUT/'gate.joblib').read_bytes()).hexdigest(),training_indices=[r['index'] for r in rows],tree=export_text(saved),results=results,regressions=failures,passed_gate=not failures,production_promotion=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run']);a=p.parse_args();globals()[a.stage]()
