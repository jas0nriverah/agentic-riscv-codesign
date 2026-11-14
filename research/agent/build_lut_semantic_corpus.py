"""Re-extract label-free LUT descriptors from archived netlists; zero synthesis."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
import joblib
import numpy as np
from lut_semantics import describe,semantic_counts
from prelut_compact_features import features
from isaforge.rtl import generate_rtl

HERE=Path(__file__).resolve().parent;OUT=HERE/'lut-semantic-diagnosis'

def run():
    sources=set();rows=[]
    def read(path):sources.add(path);return json.loads((HERE/path).read_text())
    def add(formula,label,path,member,role,old_features):
        sources.add(path)
        with ZipFile(HERE/path) as z:
            raw=z.read(member+'/gates.json');m=json.loads(raw)['modules']['candidate']
            if member.startswith('reverse-regime-validation-test-'):
                prior_path='reverse-mapping-probe/evidence.zip';sources.add(prior_path)
                with ZipFile(HERE/prior_path) as prior:
                    i=member.rsplit('-',1)[1]
                    if prior.read(i+'/gates.json')!=raw:raise ValueError('Reused netlist mismatch')
                    rtl=prior.read(i+'/candidate.v')
            else:rtl=z.read(member+'/candidate.v')
            if rtl!=generate_rtl(formula).encode():raise ValueError('Formula/RTL mismatch')
        if features(m)[:8]!=old_features:raise ValueError('Original feature replay mismatch')
        rows.append(dict(formula=formula,label=label,role=role,original=old_features,semantic=semantic_counts(m),lut_classes=describe(m),archive=path,member=member,netlist_sha256=sha256(raw).hexdigest()))
    corpus=read('prelut-development-corpus/outcome.json');counts=Counter()
    for r in corpus['rows']:
        key=(r['panel'],r['stage']);i=counts[key];counts[key]+=1
        add(r['formula'],r['label'],'prelut-development-corpus/evidence.zip',f'{key[0]}-{key[1]}-{i}','training',r['compact'][:8])
    f=read('xxhash-application/packed-freeze.json');o=read('xxhash-application/outcome.json');coverage=read('xxhash-application/coverage.json');lookup={r['formula']:(i,r['features']) for i,r in enumerate(coverage['rows'])}
    for form,label in zip(f['formulas'],o['packed_labels'],strict=True):
        i,v=lookup[form];add(form,label,'xxhash-application/feature-evidence.zip',str(i),'training',v)
    panels=['chained-add-coverage','chained-add-validation','lz4-validation','commuted-add-boundary']
    for panel in panels:
        f=read(panel+'/packed-freeze.json');o=read(panel+'/outcome.json')
        for i,(form,v,label) in enumerate(zip(f['formulas'],f['features'],o['packed_labels'],strict=True)):
            add(form,label,panel+'/feature-evidence.zip',str(i),'training' if panel=='chained-add-coverage' else panel,v)
    model=joblib.load(HERE/'chained-add-coverage/models.joblib');sources.add('chained-add-coverage/models.joblib')
    boundary=[r for r in rows if r['role']=='commuted-add-boundary'];x=np.asarray([r['original'] for r in boundary]);linear=np.maximum(0,model['positive'].predict(x));residual=model['residual'].predict(x)
    for row,a,b in zip(boundary,linear,residual,strict=True):row.update(linear=float(a),residual=float(b),prediction=float(max(0,a+b)),error=float(max(0,a+b)-row['label']))
    summaries={role:dict(rows=sum(r['role']==role for r in rows),changed_vectors=sum(r['role']==role and r['original']!=r['semantic'] for r in rows),lut_totals={k:sum(r['lut_classes'][k] for r in rows if r['role']==role) for k in ['constant','wire','inverter','logic']}) for role in sorted({r['role'] for r in rows})}
    sources.update(['lut_semantics.py','prelut_compact_features.py'])
    OUT.mkdir(exist_ok=True)
    result=dict(scope='Consumed feature diagnosis and96-row training reconstruction. No model fits, new labels, inferred physical-cost law or accuracy-improvement claim.',rows=rows,summary=summaries,source_sha256={p:sha256((HERE/p).read_bytes()).hexdigest() for p in sorted(sources)},implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    with (OUT/'outcome.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(summaries,indent=2))
    for i in [11,15]:print(i,boundary[i]['lut_classes'],boundary[i]['original'],boundary[i]['semantic'],boundary[i]['label'],boundary[i]['linear'],boundary[i]['residual'])

if __name__=='__main__':run()
