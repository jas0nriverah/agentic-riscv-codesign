"""Prospective area-transfer test on exact-new formulas from a pinned QOI build."""
import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from calibration_gate import ROOT, read, predict, run_synthesis, verify_rtl_batch
from retrieve import REVISION
from residual_support import correct

OUT=Path(__file__).resolve().parent/'qoi-pilot'
WORK=ROOT/'generated/qoi-probe'
QOI='ffb2d2cb74a1de60819b21b939f7209aa53e91c1'
SOURCE_SHA='7de6fca1a285b1c20d38f2723dec8b774eb9f144edb9710800a95feeea09375a'


def save(name,obj):
    OUT.mkdir(exist_ok=True)
    with (OUT/name).open('x') as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write('\n')


def extract(prefix):
    sys.path.insert(0,str(ROOT/'src'))
    from candidates import readProgram, extractCandidates
    source=WORK/'qoi.h'
    assert sha256(source.read_bytes()).hexdigest()==SOURCE_SHA
    elf=WORK/'qoi-gcc.elf'
    flags=['-march=rv32im','-mabi=ilp32','-O2','-ffreestanding','-fno-builtin','-DQOI_IMPLEMENTATION','-DQOI_NO_STDIO',
           '-x','c',str(source),'-nostdlib','-Wl,-e,qoi_encode','-Wl,--defsym,malloc=0x1000','-Wl,--defsym,free=0x1010','-Wl,--defsym,memset=0x1020','-o',str(elf)]
    subprocess.run([prefix+'gcc',*flags],check=True)
    program=readProgram(elf,prefix+'objdump')
    pool={}
    for function in ('qoi_encode','qoi_decode'):
        body={pc:r for pc,r in program.items() if r['symbol']==function}
        extracted=extractCandidates(body,Counter({pc:1 for pc in body}),{min(body)},4)
        for r in extracted: pool.setdefault(r['formula'],[]).append(function)
    return pool,dict(source_revision=QOI,source_sha256=SOURCE_SHA,elf_sha256=sha256(elf.read_bytes()).hexdigest(),
                     compiler=subprocess.check_output([prefix+'gcc','-dumpfullversion'],text=True).strip(),flags=flags)


def freeze(prefix, limit=16):
    pool,provenance=extract(prefix)
    history=set(read('results/control-sharing-coverage-data/historical-formulas.json'))
    for p in OUT.parent.glob('*/freeze.json'):
        history.update(json.loads(p.read_text()).get('formulas',[]))
    for p in ('application-transfer','arithmetic-stress','research-baselines'):
        history.update(r['formula'] for r in read(f'results/{p}/candidates.json'))
    fitrows=read('results/feature-comparison/rows.json')
    fitform={r['formula'] for r in fitrows}
    history.update(fitform)
    forms=sorted(set(pool)-history,key=lambda f:sha256(f.encode()).hexdigest())[:limit]
    if not forms: raise ValueError('No exact-new formulas')
    base_model=predict.load('base')
    def points(rows,features):
        return base_model.predict_features(rows,features)
    app=read('results/application-transfer/candidates.json')
    ax=predict.matrix(app,read('results/application-transfer/features.json'))
    ap=points(app,ax)
    obs=read('results/application-transfer/observations.json')['rows']
    assert [r['formula'] for r in obs]==[r['formula'] for r in app]
    eligible=np.array([i for i,r in enumerate(app) if r['formula'] not in fitform])
    spread=np.array([r['tree_disagreement_lut4'] for r in ap])
    batches={'disagreement':eligible[np.argsort(-spread[eligible],kind='stable')[:16]],
             'random':np.random.default_rng(710).choice(eligible,16,replace=False)}
    rows=[dict(formula=f) for f in forms]
    qx,_=predict.runtime.FeatureExtractor(WORK/'features',frozen_tool=base_model.frozen_tool).matrix(rows,workers=1)
    base=[r['predicted_lut4'] for r in points(rows,qx)]
    cols=read('results/feature-comparison/columns.json')
    with np.load(BytesIO(subprocess.check_output(['git','show',REVISION+':results/feature-comparison/inputs.npz'],cwd=ROOT))) as data:
        x=data['x'][:,[cols.index(c) for c in predict.runtime.mapping_columns()]]
        y=data['y']
    assert np.array_equal(y,[r['lut4_count'] for r in fitrows])
    idx=predict.runtime.mapping_indices()
    zero=predict.runtime.v5.original_zero(qx[:,:len(predict.runtime.v5.columns())])
    preds={'base':base}
    for arm,ids in batches.items():
        ids=np.sort(ids)
        model=ExtraTreesRegressor(**predict.runtime.FIXED_PARAMETERS).fit(np.vstack([x,ax[ids][:,idx]]),
                        np.r_[y,[obs[i]['measured_lut4'] for i in ids]])
        raw=model.predict(qx[:,idx])
        raw[zero]=0
        preds[arm]=[max(b,correct(b,p-b)) for b,p in zip(base,raw)]
    save('freeze.json',dict(provenance=provenance,pool_size=len(pool),novel_pool_size=len(set(pool)-history),
         formulas=forms,functions=[pool[f] for f in forms],acquired={k:v.tolist() for k,v in batches.items()},predictions=preds))


def measure():
    raw=(OUT/'freeze.json').read_bytes()
    f=json.loads(raw)
    proof=verify_rtl_batch(f['formulas'],WORK/'proof',random_vectors=256,seed=20261121,timeout=30)
    assert proof['verified']
    labels=[]
    for i,formula in enumerate(f['formulas']):
        folder=WORK/'labels'/str(i)
        result=run_synthesis(formula,folder,timeout=15)
        cells=json.loads((folder/'ice40-netlist.json').read_text())['modules']['candidate']['cells']
        label=Counter(c['type'] for c in cells.values())['SB_LUT4']
        assert label==result['ice40_lut4_count']
        labels.append(label)
    y=np.array(labels)
    metrics={}
    for arm,seq in f['predictions'].items():
        p=np.array(seq)
        err=abs(y-p)
        metrics[arm]=dict(mae=float(err.mean()),positive_mape=float(100*(err[y>0]/y[y>0]).mean()),
                          worst_under=float(max(0,max(y-p))),changed=int(sum(p!=np.array(f['predictions']['base']))),
                          caps={c:[int(sum((p<=c)&(y>c))),int(sum((p>c)&(y<=c)))] for c in (32,64,128)})
    with ZipFile(OUT/'evidence.zip','x',ZIP_DEFLATED) as z:
        for p in sorted((WORK/'labels').glob('*/*'))+sorted((WORK/'proof').iterdir())+[WORK/'qoi-gcc.elf']:
            if p.is_file():z.write(p,p.relative_to(WORK))
    save('outcome.json',dict(labels=labels,metrics=metrics,rtl_comparisons=proof['total_comparisons'],
                             freeze_sha256=sha256(raw).hexdigest(),evidence_sha256=sha256((OUT/'evidence.zip').read_bytes()).hexdigest()))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    parser.add_argument('--prefix',default='riscv-none-elf-')
    args=parser.parse_args()
    freeze(args.prefix) if args.stage=='freeze' else measure()
