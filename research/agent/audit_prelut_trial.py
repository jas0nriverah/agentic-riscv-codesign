"""Replay prospective pre-LUT model and acquisition evidence without refitting."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import joblib
import numpy as np
from audit_packed_trial import audit
from review_packed import scores
from disagreement_priority import select as disagreement
from budget_priority import select as boundary
from prelut_compact_features import features


def check(folder):
    p=Path(folder);f=json.loads((p/'packed-freeze.json').read_text());o=json.loads((p/'outcome.json').read_text());reports={}
    for ref in ['forest','supported_positive']:
        a=audit(p,'supported_residual',ref)
        for key in ['worst_under','worst_over']:
            if a['metrics']['supported_residual'][key]>a['metrics'][ref][key]+1e-12:a['reasons'].append(key+' regression')
        a['decision']='reject' if a['reasons'] else 'passes_full_panel_gate';reports[ref]=a
    with ZipFile(p/'feature-evidence.zip') as pre,ZipFile(p/'test-evidence.zip') as final:
        for i in range(16):
            if pre.read(f'{i}/candidate.v')!=final.read(f'labels/{i}/candidate.v'):raise ValueError('Feature RTL changed')
            if features(json.loads(pre.read(f'{i}/gates.json'))['modules']['candidate'])[:8]!=f['features'][i]:raise ValueError('Feature mismatch')
    # Load only the local artifact after audit() has verified its frozen hash.
    m=joblib.load(p/'models.joblib');x=np.asarray(f['features']);base=np.maximum(0,m['positive'].predict(x));outside=np.any((x<m['low'])|(x>m['high']),axis=1);forest=m['forest'].predict(x)
    for arm,pred in dict(forest=forest,supported_positive=np.where(outside,forest,base),supported_residual=np.where(outside,forest,np.maximum(0,base+m['residual'].predict(x)))).items():
        if not np.array_equal(pred,f['predictions'][arm]):raise ValueError('Prediction replay mismatch')
    if outside.tolist()!=f['outside_training_range']:raise ValueError('Routing mismatch')
    candidates=[dict(formula=form,predictions={a:v[i] for a,v in f['predictions'].items()}) for i,form in enumerate(f['formulas'])]
    expected=dict(disagreement=disagreement(candidates,k=4),boundary=boundary([dict(formula=c['formula'],prediction=c['predictions']['supported_residual']) for c in candidates],k=4))
    policies=json.loads((p/'policies.json').read_text())
    if policies!=expected:raise ValueError('Policy replay mismatch')
    reveal={};y=o['packed_labels']
    for name,selected in policies.items():
        chosen={r['formula'] for r in selected};corrected=[truth if form in chosen else pred for form,pred,truth in zip(f['formulas'],f['predictions']['supported_residual'],y)]
        reveal[name]=dict(selected=selected,metrics=scores(corrected,y),measurements=len(chosen))
    return dict(comparisons=reports,model_replay_exact=True,feature_measurement_rtl_identical=True,features_replayed=True,policies_replayed=True,
                outside_training_range=int(sum(outside)),policy_reveal=reveal)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('folder');args=parser.parse_args();print(json.dumps(check(args.folder),indent=2))
