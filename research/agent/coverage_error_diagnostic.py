"""Retrospective test of structural support as an acquisition signal."""
from hashlib import sha256
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent

def summarize(rows):
    if not rows:return dict(count=0,mae=None,total_absolute_error=0)
    errors=[abs(r['prediction']-r['measured']) for r in rows]
    return dict(count=len(rows),mae=sum(errors)/len(rows),total_absolute_error=sum(errors),
                worst_absolute_error=max(errors),caps={c:dict(false_accept=sum(r['prediction']<=c<r['measured'] for r in rows),false_reject=sum(r['measured']<=c<r['prediction'] for r in rows)) for c in (32,64,128)})

def diagnose(rows,k=4):
    if type(k) is not int or k<1 or k>len(rows):raise ValueError('Invalid acquisition budget')
    ordered=sorted(rows,key=lambda r:(r['support'],sha256(r['formula'].encode()).hexdigest()))
    chosen=ordered[:k];total=sum(abs(r['prediction']-r['measured']) for r in rows)
    captured=sum(abs(r['prediction']-r['measured']) for r in chosen)
    oracle=sum(sorted([abs(r['prediction']-r['measured']) for r in rows],reverse=True)[:k])
    return dict(budget=k,selected_formulas=[r['formula'] for r in chosen],captured_absolute_error=captured,total_absolute_error=total,
                expected_uniform_random_capture=total*k/len(rows),oracle_capture=oracle,
                captured_error_fraction=captured/total if total else None,
                unsupported=summarize([r for r in rows if r['support']==0]),supported=summarize([r for r in rows if r['support']>0]))

def main():
    source=HERE/'application-training-coverage/normalized-outcome.json'
    report=json.loads(source.read_text())
    fraw=(HERE/'heatshrink-baseline/packed-freeze.json').read_bytes();f=json.loads(fraw);o=json.loads((HERE/'heatshrink-baseline/outcome.json').read_text())
    if sha256(fraw).hexdigest()!=o['freeze_sha256']:raise ValueError('Heatshrink freeze mismatch')
    heat={form:dict(measured=y,predicted=p) for form,y,p in zip(f['formulas'],o['packed_labels'],f['predictions']['control'],strict=True)}
    panels={}
    for name,panel in report['panels'].items():
        rows=[]
        for row in panel['rows']:
            measurement=heat.get(row['formula']) if name=='heatshrink' else row['consumed_measurement']
            if measurement is None:continue
            rows.append(dict(formula=row['formula'],support=row['normalized_training_counts']['baseline1937'],measured=measurement['measured'],prediction=measurement['predicted']))
        panels[name]=dict(rows=rows,all=summarize(rows),diagnostic=diagnose(rows))
    result=dict(scope='Retrospective consumed-panel acquisition-signal diagnostic. No refitting or future improvement estimate; captured existing error is not expected training benefit. Static sample distributions differ across applications.',policy='Select4 lowest normalized structural support counts, ties by formula SHA256; uniform comparison is analytical expected capture, not a trained random-policy experiment.',source_sha256={str(p.relative_to(HERE)):sha256(p.read_bytes()).hexdigest() for p in (source,HERE/'heatshrink-baseline/packed-freeze.json',HERE/'heatshrink-baseline/outcome.json')},panels=panels,fits=0,new_labels=0)
    out=HERE/'coverage-error-diagnostic';out.mkdir(exist_ok=True)
    with (out/'outcome.json').open('x') as stream:json.dump(result,stream,indent=2)
    for name,p in panels.items():
        d=p['diagnostic'];print(name,'unsupported',d['unsupported'],'supported',d['supported'],'capture',d['captured_absolute_error'],'random expectation',d['expected_uniform_random_capture'])

if __name__=='__main__':main()
