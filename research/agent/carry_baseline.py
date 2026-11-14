"""Retrospective carry-only baseline using historical training cohorts, excluding validation labels."""
import json
from pathlib import Path
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from calibration_gate import ROOT, predict
from qoi_resources import audit

HERE = Path(__file__).resolve().parent

def run():
    xs, ys, formulas, sources = [], [], set(), []
    for folder in sorted((ROOT/'results').glob('*-data')):
        if not all((folder/name).exists() for name in ('labels.json','candidates.json','features.json')):
            continue
        labels=json.loads((folder/'labels.json').read_text())
        rows=json.loads((folder/'candidates.json').read_text())
        if not isinstance(labels,list) or not labels or not all('carry' in r for r in labels):
            continue
        by_formula={r['formula']:r for r in labels}
        x=predict.matrix(rows,json.loads((folder/'features.json').read_text()))
        added=0
        for row, features in zip(rows,x):
            f=row['formula']
            if f in formulas: continue
            label=by_formula[f]
            if label.get('status')!='complete': continue
            formulas.add(f); xs.append(features); ys.append(label['carry']); added+=1
        sources.append(dict(path=str(folder.relative_to(ROOT)),added=added))
    resources=audit()['rows']
    assert not formulas & {r['formula'] for r in resources}
    model=predict.load('base')
    qx,_=predict.runtime.FeatureExtractor(ROOT/'generated/carry-baseline-features',frozen_tool=model.frozen_tool).matrix(resources,workers=1)
    idx=predict.runtime.mapping_indices()
    forest=ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(np.asarray(xs)[:,idx],ys)
    predictions=forest.predict(qx[:,idx]); actual=np.array([r['carry'] for r in resources])
    def score(p):
        return dict(mae=float(np.mean(abs(p-actual))),worst_under=float(max(0,max(actual-p))),
                    comparison_mae=float(np.mean([abs(a-b) for r,a,b in zip(resources,p,actual) if 'slt' in r['formula']])))
    return dict(scope='Retrospective diagnostic on consumed QOI labels. Fixed 217 features and 300-tree fit. No model selection or promotion.',
                training_rows=len(ys),sources=sources,training_comparison_formulas=sum('slt' in f for f in formulas),
                metrics=dict(forest=score(predictions),median=score(np.full(len(actual),np.median(ys)))),
                rows=[dict(**r,predicted_carry=float(p)) for r,p in zip(resources,predictions)])

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
