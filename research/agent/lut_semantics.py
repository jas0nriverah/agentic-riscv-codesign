"""Local LUT semantics after literal constants and repeated nets; no propagation."""
from collections import Counter
from prelut_compact_features import features


def classify(cell):
    if cell['type']!='$lut':raise ValueError('Expected LUT')
    pins=cell['connections']['A'];params=cell['parameters'];width=int(params['WIDTH'],2);table=params['LUT']
    if not 0<=width<=6 or len(pins)!=width or len(table)!=2**width or set(table)-{'0','1'}:raise ValueError('Unsupported LUT dimensions or unknown truth value')
    if any(not(type(p) is int and p>=0 or type(p) is str and p in ('0','1')) for p in pins):raise ValueError('Unknown input pin')
    nets=sorted(set(p for p in pins if type(p) is int));lookup={n:i for i,n in enumerate(nets)};truth=[]
    for assignment in range(2**len(nets)):
        address=sum((int(p) if type(p) is str else (assignment>>lookup[p])&1)<<i for i,p in enumerate(pins))
        truth.append(int(table[-1-address]))
    if len(set(truth))==1:return 'constant'
    for bit in range(len(nets)):
        projection=[(a>>bit)&1 for a in range(len(truth))]
        if truth==projection:return 'wire'
        if truth==[1-v for v in projection]:return 'inverter'
    return 'logic'


def describe(module):
    counts=Counter(classify(c) for c in module['cells'].values() if c['type']=='$lut')
    return {k:counts[k] for k in ['constant','wire','inverter','logic']}


def semantic_counts(module):
    base=features(module)[:8];summary=describe(module)
    # Candidate eight-feature replacement: remove constants/wires, retain
    # inversions as NOT count and nontrivial LUTs as LUT count. Not physical area.
    base[0]+=summary['inverter'];base[6]=summary['logic']
    return base
