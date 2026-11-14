"""Audit all integer budgets1..2048 for the exact specialist on consumed panels."""
import json
from pathlib import Path
from residual_integer_audit import counts
HERE=Path(__file__).resolve().parent

def run():
    current=json.loads((HERE/'power-exact-specialist/outcome.json').read_text());old=json.loads((HERE/'residual-resolution/outcome.json').read_text());results={}
    for panel,r in current['results'].items():
        y=json.loads((HERE/panel/'outcome.json').read_text())['packed_labels'];a,_=counts(old['results'][panel]['responses']['candidate'],y);b,_=counts(r['responses'],y)
        results[panel]={k:dict(worse_caps=[i+1 for i in range(2048) if b[k][i]>a[k][i]],improved_caps=[i+1 for i in range(2048) if b[k][i]<a[k][i]]) for k in a}
    passed=not any(v['worse_caps'] for r in results.values() for v in r.values())
    with (HERE/'power-exact-specialist/integer-cap-audit.json').open('x') as f:json.dump(dict(results=results,passed=passed,scope='Consumed circuit-cap sensitivity, not independent risk estimate.'),f,indent=2);f.write('\n')
    print('All-cap nonregression:',passed)
if __name__=='__main__':run()
