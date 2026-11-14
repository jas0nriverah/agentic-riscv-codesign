"""Replay one measured template trial as feedback before selecting next corrections."""
import argparse
import hashlib
import json
from statistics import mean

from retrieval_transfer_trial import PATTERNS, OUT as PRIOR_OUT, ROOT, freeze, measure
from retrieve import git

PRIOR = '7ee271071b696e79bab16228c3f9a5b90e7627de'
OUT = PRIOR_OUT.parent/'feedback-abstention-pilot'
WORK = ROOT/'generated/feedback-abstention-pilot'


def gate():
    def source(file):
        return git('show', f'{PRIOR}:research/agent/retrieval-transfer-pilot/{file}.json')
    raw = source('freeze')
    f = json.loads(raw)
    o = json.loads(source('outcome'))
    if hashlib.sha256(raw.encode()).hexdigest() != o['freeze_sha256']:
        raise ValueError('Historical freeze mismatch')
    allowed, evidence = [], []
    for pattern,_ in PATTERNS:
        ids = [i for i,formula in enumerate(f['formulas']) if any(
            pattern.format(v)==formula for v in range(1,288))]
        if len(ids)!=4:
            raise ValueError('Expected four historical cases per template')
        def scores(key):
            residuals=[o['labels'][i]-f[key][i] for i in ids]
            return dict(mae=mean(map(abs,residuals)),worst_under=max(0,max(residuals)))
        b,p=scores('base'),scores('retrieved')
        allowed.append(p['mae']<b['mae'] and p['worst_under']<=b['worst_under'])
        evidence.append(dict(revision=PRIOR,pattern=pattern,indices=ids,base=b,retrieved=p))
    return allowed,evidence


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','measure'])
    if parser.parse_args().stage=='freeze':
        freeze(OUT,WORK,gate())
    else:
        measure(OUT,WORK,('base','retrieved','guarded'),20261120)
