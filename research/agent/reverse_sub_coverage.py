"""Bounded reverse-subtraction coverage following the consumed AES diagnosis."""
from hashlib import sha256
import json
import subprocess
import comparator_coverage as trial
trial.OUT=trial.HERE/'reverse-sub-coverage';trial.WORK=trial.ROOT/'generated/reverse-sub-coverage'

def prepare():
    from shift_coverage import normalized
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        if trial.OUT in p.parents:continue
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['sub(addi(0,{}),in0)','sub(addi(0,{}),slli(in0,1))','xor(sub(addi(0,{}),in0),in1)','sub(addi(0,{}),srli(in0,3))']
    constants=[-65,-33,-32,-31,-17,-15,-9,-8,-7,-3,-2,-1,1,2,3,7,8,9,15,17,31,32,33,65]
    train=[];test=[]
    for pattern in patterns:
        options=[pattern.format(k) for k in constants if normalized(pattern.format(k)) not in history]
        choices=sorted(options,key=lambda f:sha256(f.encode()).hexdigest())[:8]
        if len(choices)!=8:raise ValueError('Insufficient novel formulas')
        train.extend(choices[:4]);test.extend(choices[4:])
    if len(set(train+test))!=32:raise ValueError('Split overlap')
    trial.OUT.mkdir(exist_ok=True)
    trial.save('plan.json',dict(train=train,test=test,patterns=patterns,history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=trial.ROOT,text=True).strip(),history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),diagnosis_sha256=sha256((trial.HERE/'aes-feature-diagnosis/outcome.json').read_bytes()).hexdigest(),scope='Related synthetic parameter/composition coverage, not new independent application transfer. AES formula excluded and AES/heatshrink labels retained only for consumed replay.',selection='First8 normalized-new formulas by SHA256 per prescribed shape; first4 train and last4 validation; no prediction or label selection',budget=dict(fits=2,training_labels=16,validation_labels=16,workers=1),models='Original1937 vs added16=1953; same217 features and300-tree parameters',gate='All fresh pooled/subgroup MAE, both tails and cap32/64/128 false accepts/rejects no worse; inspect all consumed application endpoints. Freeze predictions before labels.'))

def train():
    trial.measure_training();o=trial.read('training.json')
    trial.save('train.json',dict(packed_labels=[r['packed_logic_cells'] for r in o['training']],training_sha256=sha256((trial.OUT/'training.json').read_bytes()).hexdigest()))


from comparator_coverage import ROOT,HERE,predict,blob,np,ExtraTreesRegressor
OUT=trial.OUT;WORK=trial.WORK
save=trial.save;read=trial.read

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
    assert not fitforms&set(plan['train']+plan['test']) and not set(plan['train'])&set(plan['test'])
    tx,_=extractor.matrix([dict(formula=f) for f in plan['train']],workers=1)
    models={a:ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(mx,my) for a,mx,my in [('control',x,y),('coverage',np.vstack([x,tx[:,idx]]),y+read('train.json')['packed_labels'])]}
    def predictions(forms):
        qx,_=extractor.matrix([dict(formula=f) for f in forms],workers=1)
        return {a:m.predict(qx[:,idx]).tolist() for a,m in models.items()}
    consumed={}
    for name,panel in json.loads((HERE/'packed-features.json').read_text())['panels'].items():
        p=predictions(panel['formulas']); assert np.array_equal(p['control'],panel['predictions']['selected'])
        consumed[name]=dict(formulas=panel['formulas'],labels=panel['labels'],predictions=p)
    for name in ('shift-expert-validation','shift-input-validation','jsmn-transfer','heatshrink-baseline','aes-baseline'):
        folder=HERE/name;old=json.loads((folder/'packed-freeze.json').read_text());truth=json.loads((folder/'outcome.json').read_text())
        pred=predictions(old['formulas'])
        if pred['control']!=old['predictions']['control']:raise ValueError('Control replay mismatch')
        consumed[name]=dict(formulas=old['formulas'],labels=truth['packed_labels'],predictions=pred)
    save('consumed-replay.json',consumed)
    save('packed-freeze.json',dict(formulas=plan['test'],predictions=predictions(plan['test']),training_rows=dict(control=1937,coverage=1953),parameters=predict.runtime.FIXED_PARAMETERS,source_sha256={p:sha256((OUT/p).read_bytes()).hexdigest() for p in ('plan.json','train.json')}))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','train','freeze','test']);a=p.parse_args()
    {'prepare':prepare,'train':train,'freeze':freeze,'test':trial.validation}[a.stage]()
