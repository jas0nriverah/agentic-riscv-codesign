"""Complete saved-pool applicability audit, without new extraction or labels."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from power_exact_specialist import descriptor,estimate
from power_specialist_inference import load_specialist
HERE=Path(__file__).resolve().parent

def reason(model,formula):
    d=descriptor(formula)
    if d is None:return 'outside_addition_syntax'
    if d[0] not in model['constants']:return 'unmeasured_constant'
    e=estimate(model,formula)
    if e is None:return 'outside_shift_range'
    if e['extrapolation']:return 'extrapolation_disabled'
    return 'syntactically_eligible'

def run():
    model=load_specialist();results={};hashes={}
    for name in ('lz4-application','xxhash-application'):
        path=HERE/name/'inventory.json';data=json.loads(path.read_text());hashes[str(path.relative_to(HERE))]=sha256(path.read_bytes()).hexdigest()
        if len(data['pool'])!=data['pool_count']:raise ValueError('Inventory count mismatch')
        rows=[dict(formula=r['formula'],functions=r['functions'],reason=reason(model,r['formula'])) for r in data['pool']]
        results[name]=dict(pool_count=len(rows),counts=dict(Counter(r['reason'] for r in rows)),rows=rows,source_revision=data['source_revision'],extraction_scope=data['scope'])
        print(name,results[name]['counts'])
    out=HERE/'power-application-coverage';out.mkdir(exist_ok=True)
    with (out/'outcome.json').open('x') as f:json.dump(dict(source_sha256=hashes,model_sha256=sha256((HERE/'power-exact-specialist/model.json').read_bytes()).hexdigest(),implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),scope='Complete saved static extraction pools; syntax eligibility is an upper bound before baseline support checks, not runtime-weighted applicability.',results=results),f,indent=2);f.write('\n')
if __name__=='__main__':run()
