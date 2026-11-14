"""Symmetric post-hoc integer-policy audit; does not rewrite frozen predictions."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from prelut_compact_comparison import metrics

HERE=Path(__file__).resolve().parent

def integer_predictions(values):
    x=np.asarray(values,dtype=float)
    if x.ndim!=1 or not np.isfinite(x).all() or (x<0).any():
        raise ValueError('Expected finite nonnegative prediction vector')
    return np.rint(x)


def audit():
    source=HERE/'prelut-residual-comparison/outcome.json';data=HERE/'prelut-development-corpus/outcome.json'
    old=json.loads(source.read_text());rows=json.loads(data.read_text())['rows'];y=np.asarray([r['label'] for r in rows]);results={}
    for axis,r in old['results'].items():
        arms={}
        for name,a in r['arms'].items():
            p=integer_predictions(a['predictions'])
            arms[name]=dict(predictions=p.tolist(),metrics=metrics(p,y,rows))
        comparisons={}
        for reference in ['forest','supported_positive']:
            comparisons[reference]={candidate:[k for k,v in arms[candidate]['metrics'].items() if v>arms[reference]['metrics'][k]+1e-12]
                for candidate in ['residual','supported_residual']}
        results[axis]=dict(arms=arms,regressions=comparisons)
    return dict(scope='Post-hoc consumed development replay. Same nearest-integer ties-to-even rule applied to all arms; no fitting, threshold search, new measurements or independent claim.',
                source_sha256=sha256(source.read_bytes()).hexdigest(),data_sha256=sha256(data.read_bytes()).hexdigest(),
                implementation_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),results=results)

if __name__=='__main__':print(json.dumps(audit(),indent=2))
