"""Check graph feature separability on consumed netlists; not predictive evaluation."""
from hashlib import sha256
import json
from pathlib import Path
import time
from zipfile import ZipFile
from prelut_graph_features import features, BINS, ROUNDS

HERE=Path(__file__).resolve().parent

def probe():
    path=HERE/'reverse-mapping-probe/evidence.zip'
    target=json.loads((HERE/'reverse-regime-validation/outcome.json').read_text())['packed_labels']
    started=time.monotonic();matrix=[]
    with ZipFile(path) as archive:
        for i in range(16):
            module=json.loads(archive.read(f'{i}/gates.json'))['modules']['candidate']
            matrix.append(features(module))
    elapsed=time.monotonic()-started
    collisions=[dict(a=i,b=j,labels=[target[i],target[j]]) for i in range(16) for j in range(i)
                if matrix[i]==matrix[j] and target[i]!=target[j]]
    return dict(scope='Consumed representation diagnostic; target labels used only for collision audit, not extraction. No fit or accuracy gain.',
                source_sha256=sha256(path.read_bytes()).hexdigest(),implementation_sha256=sha256((HERE/'prelut_graph_features.py').read_bytes()).hexdigest(),
                bins_per_stage=BINS,refinement_rounds=ROUNDS,columns=len(matrix[0]),rows=len(matrix),seconds=elapsed,
                original_collision_pair_different_coordinates=sum(a!=b for a,b in zip(matrix[13],matrix[14])),
                conflicting_target_collisions=collisions,features=matrix)

if __name__=='__main__':print(json.dumps(probe(),indent=2))
