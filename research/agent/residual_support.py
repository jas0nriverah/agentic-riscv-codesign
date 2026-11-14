"""Cross-fit four-example median residuals on the historical arithmetic panel."""
import json
from collections import defaultdict
from statistics import mean, median
from math import inf, nextafter
from check_width_transfer import read
from retrieve import REVISION

CAPS = (32, 64, 128)


def correct(base, shift):
    point = max(0, base + shift)
    for cap in CAPS:
        point = min(point, cap) if base <= cap else max(point, nextafter(float(cap), inf))
    return point


def run():
    groups = defaultdict(list)
    for r in read('results/arithmetic-stress/observations.json')['rows']:
        groups[r['group']].append(r)
    cases, offsets = [], []
    for name, rows in groups.items():
        assert len(rows) == 8 and len({r['formula'] for r in rows}) == 8
        for held_parity in (0, 1):
            calibration = rows[1-held_parity::2]
            held = rows[held_parity::2]
            shift = median(r['measured_lut4']-r['predictions']['base'] for r in calibration)
            offsets.append(dict(template=name,held_parity=held_parity,shift=shift,
                                calibration_ids=[r['id'] for r in calibration]))
            for r in held:
                base = r['predictions']['base']
                adjusted = correct(base,shift)
                assert all((base<=c)==(adjusted<=c) for c in CAPS)
                cases.append(dict(template=name,id=r['id'],formula=r['formula'],held_parity=held_parity,
                                  measured=r['measured_lut4'],base=base,adjusted=adjusted))
    assert len({r['id'] for r in cases})==len(cases)==32
    def score(rows):
        return {key:dict(mae=mean(abs(r[key]-r['measured']) for r in rows),
                         mape=mean(100*abs(r[key]-r['measured'])/r['measured'] for r in rows if r['measured']>0),
                         worst_under=max(0,max(r['measured']-r[key] for r in rows))) for key in ('base','adjusted')}
    return dict(revision=REVISION,metrics=score(cases),templates={g:score([r for r in cases if r['template']==g])
               for g in groups},offsets=offsets,cases=cases)


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
