"""Retrospective measurement-allocation replay, with labels withheld from ranking."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from disagreement_priority import select
from budget_priority import select as boundary
from prelut_compact_comparison import metrics

HERE=Path(__file__).resolve().parent

def replay():
    source=HERE/'prelut-residual-comparison/outcome.json';data=HERE/'prelut-development-corpus/outcome.json'
    trials=json.loads(source.read_text());rows=json.loads(data.read_text())['rows'];y=np.array([r['label'] for r in rows]);results={}
    for axis,r in trials['results'].items():
        candidates=[dict(formula=row['formula'],predictions={a:r['arms'][a]['predictions'][i] for a in ['forest','supported_positive','supported_residual']}) for i,row in enumerate(rows)]
        base=np.array(r['arms']['supported_residual']['predictions']);before=metrics(base,y,rows)
        policies=dict(disagreement=select(candidates,k=4),boundary=boundary([dict(formula=c['formula'],prediction=c['predictions']['supported_residual']) for c in candidates],k=4))
        results[axis]=dict(before=before,policies={})
        for name,selection in policies.items():
            chosen={r['formula'] for r in selection};mask=np.array([r['formula'] in chosen for r in rows])
            corrected=np.where(mask,y,base)
            results[axis]['policies'][name]=dict(selected=selection,measurements=int(sum(mask)),after=metrics(corrected,y,rows),
                captured_absolute_error=float(abs(base[mask]-y[mask]).sum()))
        results[axis]['uniform_random_expected_remaining_errors']={key:value*(1-4/len(rows)) for key,value in before.items() if 'false_' in key}
    return dict(scope='Consumed development replay, not prospective acquisition validation. Four previously measured labels revealed per64-case panel after ranking; correction measures workflow effect, not improved ML predictions. Random comparison is exact expectation, not a sampled trial.',
                source_sha256=sha256(source.read_bytes()).hexdigest(),data_sha256=sha256(data.read_bytes()).hexdigest(),
                policy_sha256=sha256((HERE/'disagreement_priority.py').read_bytes()).hexdigest(),results=results)

if __name__=='__main__':print(json.dumps(replay(),indent=2))
