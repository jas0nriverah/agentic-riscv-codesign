"""Evaluate cap projection on archived held-program refits, including tail regressions."""
import json
from statistics import mean
from residual_support import CAPS, correct
from retrieve import git

REV = '753a749c06604c7256447b07a8a3f7ae765518b6'


def run(upward_only=False):
    data = json.loads(git('show', f'{REV}:research/agent/application-refit.json'))
    programs = {}
    for p in data['programs']:
        rows = p['predictions']
        outcomes = {}
        for arm in ('base', 'disagreement', 'random'):
            base = [r['base'] for r in rows]
            points = [correct(r['base'],r[arm]-r['base']) for r in rows]
            if upward_only:
                points = [max(b,v) for b,v in zip(base,points)]
            assert all((v<=c)==(b<=c) for v,b in zip(points,base) for c in CAPS)
            errors = [r['actual']-v for r,v in zip(rows,points)]
            outcomes[arm] = dict(mae=mean(map(abs,errors)), worst_under=max(0,max(errors)),
                                 changed=sum(v!=b for v,b in zip(points,base)),
                                 projected=sum(abs(v-r[arm])>1e-12 for r,v in zip(rows,points)))
        programs[p['program']] = outcomes
    arms = {}
    for arm in ('base','disagreement','random'):
        arms[arm] = dict(macro_mae=mean(v[arm]['mae'] for v in programs.values()),
                         worst_under=max(v[arm]['worst_under'] for v in programs.values()),
                         tail_regressions=[name for name,v in programs.items()
                                           if v[arm]['worst_under']>v['base']['worst_under']+1e-12])
    return dict(revision=REV, programs=programs,summary=arms)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upward-only',action='store_true')
    print(json.dumps(run(parser.parse_args().upward_only),indent=2))
