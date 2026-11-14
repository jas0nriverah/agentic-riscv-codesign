"""Retrieve residuals across programs, excluding every formula in the held-out program."""
from collections import defaultdict
import json
from statistics import mean, median

from check_width_transfer import read
from predict_calibrated import predict
from residual_support import correct


def signature(node):
    # Immediate magnitude varies within a pattern. Preserve identity of inputs,
    # operator order, and distinction between constants and variable operands.
    if isinstance(node.value, int):
        return '#'
    return (node.value, tuple(signature(child) for child in node.children))


def run():
    data=read('results/application-transfer/observations.json')
    records=data['rows']
    keys={r['formula']:signature(predict.parse_formula(r['formula'])) for r in records}
    assert len(keys)==len(records)
    evaluations=[]
    for outcome in data['outcomes']:
        program=outcome['program']
        support=defaultdict(list)
        for row in records:
            if program not in row['programs']:
                support[keys[row['formula']]].append(row)
        rows=[]
        for row in records:
            if program not in row['programs']:
                continue
            matches=support[keys[row['formula']]]
            base=row['predictions']['base']
            adjusted=base
            if len(matches)>=4:
                residuals=[r['measured_lut4']-r['predictions']['base'] for r in matches]
                adjusted=correct(base,median(residuals))
            assert all((base<=cap)==(adjusted<=cap) for cap in (32,64,128))
            rows.append(dict(formula=row['formula'],measured=row['measured_lut4'],base=base,adjusted=adjusted,
                             support=len(matches),source_ids=[r['id'] for r in matches] if len(matches)>=4 else []))
        summary=dict(program=program, family=outcome['family'],count=len(rows))
        if rows:
            summary.update(eligible=sum(r['support']>=4 for r in rows),
                           changed=sum(r['adjusted']!=r['base'] for r in rows),
                           metrics={p:dict(mae=mean(abs(r[p]-r['measured']) for r in rows),
                                           worst_under=max(0,max(r['measured']-r[p] for r in rows))) for p in ('base','adjusted')},
                           routed=[r for r in rows if r['support']>=4])
        evaluations.append(summary)
    def primary(key):
        families=defaultdict(list)
        for row in evaluations:
            if row['count']: families[row['family']].append(row['metrics'][key]['mae'])
        return mean(map(mean,families.values()))
    return dict(programs=evaluations, primary_family_mae={key:primary(key) for key in ('base','adjusted')})


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
