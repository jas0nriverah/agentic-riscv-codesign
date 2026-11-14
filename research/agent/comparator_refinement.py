"""Execute the bounded coverage proposal with a frozen train/validation split."""
import argparse
from hashlib import sha256
import json
import re
import subprocess
from zipfile import ZipFile
import comparator_coverage as trial
from experiment_contract import validate
from review_comparator import review
SOURCE=trial.OUT
trial.OUT=trial.HERE/'comparator-refinement'
trial.WORK=trial.ROOT/'generated/comparator-refinement'


def prepare():
    proposal_raw=(trial.HERE/'comparator-next-proposal.json').read_bytes()
    proposal=json.loads(proposal_raw)['proposal'];checked=validate(proposal,review())
    if not checked['valid']:raise ValueError(checked['errors'])
    history=set()
    def collect(v):
        if isinstance(v,str) and '(' in v:
            try:history.add(trial.base.normalized(v))
            except ValueError:pass
        elif isinstance(v,list):
            for x in v:collect(x)
        elif isinstance(v,dict):
            for x in v.values():collect(x)
    for p in sorted((trial.ROOT/'results').rglob('*.json'))+sorted(trial.HERE.rglob('*.json')):
        if trial.OUT in p.parents:continue
        try:collect(json.loads(p.read_text()))
        except (ValueError,UnicodeDecodeError):pass
    patterns=['or(addi(in0,7),sltiu(sltiu(addi(in1,{}),3),1))',
              'xor(in0,sltiu(sltiu(addi(in1,{}),7),1))',
              'or(addi(in0,13),sltiu(sltiu(addi(in1,{}),5),1))',
              'xor(addi(in0,7),sltiu(sltiu(addi(in1,{}),7),1))']
    train=[];test=[]
    for pattern in patterns:
        options=[pattern.format(k) for k in range(5121,5185) if trial.base.normalized(pattern.format(k)) not in history]
        selected=sorted(options,key=lambda f:sha256(f.encode()).hexdigest())[:8]
        if len(selected)!=8:raise ValueError('Insufficient fresh formulas')
        train.extend(selected[:4]);test.extend(selected[4:])
    if len(set(train+test))!=32:raise ValueError('Split overlap')
    trial.OUT.mkdir(exist_ok=True)
    trial.save('plan.json',dict(train=train,test=test,patterns=patterns,
        proposal_sha256=sha256(proposal_raw).hexdigest(),proposal_validation=checked,
        prior_training_sha256=sha256((SOURCE/'training.json').read_bytes()).hexdigest(),
        prior_training_formulas=[r['formula'] for r in json.loads((SOURCE/'training.json').read_text())['training']],
        baseline_rows=1953,candidate_rows=1969,budget=proposal['budget'],
        history_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=trial.ROOT,text=True).strip(),
        history_sha256=sha256('\n'.join(sorted(history)).encode()).hexdigest(),
        selection='First8 normalized-new formulas by SHA256 in each prescribed template; first4 train, last4 test; no predictions or labels',
        scope='Related transformed-input comparator templates; not independent application validation or guaranteed budget risk',
        validation=proposal['validation']))
    print('Plan frozen:16 training,16 reserved validation; no new labels yet')


def train():
    trial.measure_training()
    outcome=trial.read('training.json')
    with ZipFile(trial.OUT/'training-packed-evidence.zip') as z:
        for i,row in enumerate(outcome['training']):
            net=json.loads(z.read(f'train/labels/{i}/packed.json'))
            count=sum(c['type']=='ICESTORM_LC' for c in net['modules']['top']['cells'].values())
            logged=int(re.search(r'ICESTORM_LC:\s+(\d+)/',z.read(f'train/labels/{i}/pack.log').decode()).group(1))
            if count!=row['packed_logic_cells'] or count!=logged:raise ValueError('Training evidence count mismatch')
    trial.save('train.json',dict(packed_labels=[r['packed_logic_cells'] for r in outcome['training']],training_sha256=sha256((trial.OUT/'training.json').read_bytes()).hexdigest()))
    print('Training archive counts independently cross-checked')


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
    prior_raw=(SOURCE/'training.json').read_bytes()
    if sha256(prior_raw).hexdigest()!=plan['prior_training_sha256']:raise ValueError('Prior training changed')
    prior=json.loads(prior_raw)['training']
    if [r['formula'] for r in prior]!=plan['prior_training_formulas']:raise ValueError('Prior formula identity changed')
    if set(plan['test']+plan['train'])&{r['formula'] for r in prior}:raise ValueError('Prior overlap')
    px,_=extractor.matrix([dict(formula=r['formula']) for r in prior],workers=1)
    x=np.vstack([x,px[:,idx]]);y += [r['packed_logic_cells'] for r in prior]
    if len(y)!=1953:raise ValueError('Unexpected baseline size')
    tx,_=extractor.matrix([dict(formula=f) for f in plan['train']],workers=1)
    models={a:ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(mx,my) for a,mx,my in [('control',x,y),('coverage',np.vstack([x,tx[:,idx]]),y+read('train.json')['packed_labels'])]}
    def predictions(forms):
        qx,_=extractor.matrix([dict(formula=f) for f in forms],workers=1)
        return {a:m.predict(qx[:,idx]).tolist() for a,m in models.items()}
    consumed={}
    for name,panel in json.loads((HERE/'packed-features.json').read_text())['panels'].items():
        p=predictions(panel['formulas'])
        consumed[name]=dict(formulas=panel['formulas'],labels=panel['labels'],predictions=p)
    for name in ('shift-expert-validation','shift-input-validation','jsmn-transfer'):
        folder=HERE/name;old=json.loads((folder/'packed-freeze.json').read_text());truth=json.loads((folder/'outcome.json').read_text())
        pred=predictions(old['formulas'])

        consumed[name]=dict(formulas=old['formulas'],labels=truth['packed_labels'],predictions=pred)
    previous=json.loads((SOURCE/'consumed-replay.json').read_text())
    for name,panel in previous.items():
        if consumed[name]['predictions']['control']!=panel['predictions']['coverage']:raise ValueError('Prior coverage replay mismatch')
    for name in ('comparator-coverage','comparator-transfer'):
        folder=HERE/name;old=json.loads((folder/'packed-freeze.json').read_text());truth=json.loads((folder/'outcome.json').read_text())
        pred=predictions(old['formulas'])
        if pred['control']!=old['predictions']['coverage']:raise ValueError('Consumed comparator replay mismatch')
        consumed[name]=dict(formulas=old['formulas'],labels=truth['packed_labels'],predictions=pred)
    save('consumed-replay.json',consumed)
    save('packed-freeze.json',dict(formulas=plan['test'],predictions=predictions(plan['test']),training_rows=dict(control=1953,coverage=1969),parameters=predict.runtime.FIXED_PARAMETERS,source_sha256={p:sha256((OUT/p).read_bytes()).hexdigest() for p in ('plan.json','train.json')}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','train','freeze','test']);a=p.parse_args()
    {'prepare':prepare,'train':train,'freeze':freeze,'test':trial.validation}[a.stage]()
