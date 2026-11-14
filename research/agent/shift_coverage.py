"""Fixed packed-area coverage experiment with prediction-before-label validation."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
import packed_validation as native
from packed_features import ROOT,predict,blob,HERE

OUT=HERE/'shift-coverage'; WORK=ROOT/'generated/shift-coverage'
native.trial.OUT=OUT; native.trial.WORK=WORK

def save(name,value): native.trial.save(name,value)
def read(name): return json.loads((OUT/name).read_text())
def normalized(formula):
    def visit(node):
        children=[visit(c) for c in node.children]
        if node.value in ('sll','srl','sra') and len(node.children)==2:
            count=node.children[1]
            if count.value=='addi' and isinstance(count.children[1].value,int):
                children[1]='addi('+visit(count.children[0])+','+str(count.children[1].value%32)+')'
        return str(node.value)+('('+','.join(children)+')' if children else '')
    return visit(predict.parse_formula(formula))

def prepare():
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((ROOT/'results').rglob('*.json'))+sorted(HERE.rglob('*.json')):
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['sll(xor(in0,in1),addi(in1,{}))','sll(add(in0,in1),addi(in1,{}))','srl(in0,addi(in1,{}))','sra(in0,addi(in1,{}))']
    forms=[]
    for pattern in patterns:
        choices=[pattern.format(1024+k) for k in [4,12,20,28,16,0,8,24]+[k for k in range(32) if k%4]]
        choices=[f for f in choices if normalized(f) not in history][:4]
        if len(choices)!=4:raise ValueError('Insufficient normalized-new formulas')
        forms.extend(choices)
    assert len(set(map(normalized,forms)))==16
    save('plan.json',dict(formulas=forms,scope='Four changed operand/direction groups; exclude known direct-shift addi-count modulo32 equivalents, not general semantic equivalence',fits=2,workers=1,target_measurements=16,normalized_history_size=len(history),training_source='research/agent/shift-offset-map',exclude_fitted_residues=[2,21,24,31],gate='Require all fresh subgroup MAEs and cap error counts no worse than control; audit consumed panels separately'))

def freeze():
    plan=read('plan.json'); original=json.loads((ROOT/'results/feature-comparison/rows.json').read_text())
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
    assert not fitforms&set(plan['formulas'])
    source=HERE/'shift-offset-map'
    labels=json.loads((source/'outcome.json').read_text())['packed_labels']
    assert json.loads((source/'columns.json').read_text())==list(predict.runtime.mapping_columns())
    with np.load(source/'features.npz') as data:mx=data['x']
    ids=[i for i in range(32) if i not in plan['exclude_fitted_residues']]
    assert len(ids)==28
    models={a:ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(xx,yy) for a,xx,yy in [('control',x,y),('coverage',np.vstack([x,mx[ids]]),y+[labels[i] for i in ids])]}
    def predictions(forms):
        qx,_=extractor.matrix([dict(formula=f) for f in forms],workers=1)
        return {a:m.predict(qx[:,idx]).tolist() for a,m in models.items()}
    consumed={}
    for name,panel in json.loads((HERE/'packed-features.json').read_text())['panels'].items():
        p=predictions(panel['formulas']); assert np.array_equal(p['control'],panel['predictions']['selected'])
        consumed[name]=dict(formulas=panel['formulas'],labels=panel['labels'],predictions=p)
    app=json.loads((HERE/'jsmn-transfer/packed-freeze.json').read_text()); truth=json.loads((HERE/'jsmn-transfer/outcome.json').read_text())
    apppred=predictions(app['formulas']); assert apppred['control']==app['predictions']['control']
    consumed['jsmn']=dict(formulas=app['formulas'],labels=truth['packed_labels'],predictions=apppred,scope='Consumed; contains a semantic equivalent of new training residue4, so no independent transfer claim')
    save('consumed-replay.json',consumed)
    save('packed-freeze.json',dict(formulas=plan['formulas'],predictions=predictions(plan['formulas']),training_rows=dict(control=1937,coverage=1965),parameters=predict.runtime.FIXED_PARAMETERS,source_sha256={p:sha256((OUT/p).read_bytes()).hexdigest() for p in ('plan.json',)}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','freeze','test']);s=p.parse_args().stage
    {'prepare':prepare,'freeze':freeze,'test':native.measure}[s]()
