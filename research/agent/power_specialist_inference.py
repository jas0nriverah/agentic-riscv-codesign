"""Opt-in research integration of the validated scoped affine specialist."""
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
from power_exact_specialist import estimate
HERE=Path(__file__).resolve().parent

def load_specialist():
    path=HERE/'power-exact-specialist/model.json';outcome=json.loads((HERE/'power-exact-specialist/outcome.json').read_text())
    if sha256(path.read_bytes()).hexdigest()!=outcome['model_sha256']:raise ValueError('Specialist artifact changed')
    return json.loads(path.read_text())

def apply_specialist(baseline,formula,*,allow_extrapolation=False):
    if type(allow_extrapolation) is not bool:raise ValueError('Explicit boolean extrapolation flag required')
    cap=baseline.get('cap')
    if type(cap) is not int or cap<=0:raise ValueError('Positive integer caller cap required')
    status=baseline.get('status');prediction=baseline.get('predicted_cells')
    if status=='requires_measurement':
        if prediction is not None or baseline.get('estimated_within_budget') is not None:raise ValueError('Abstention has a budget estimate')
        return deepcopy(baseline)
    if status!='estimate_only' or isinstance(prediction,bool) or not isinstance(prediction,(int,float)) or not math.isfinite(prediction) or prediction<0:raise ValueError('Invalid baseline estimate')
    if type(baseline.get('estimated_within_budget')) is not bool or baseline['estimated_within_budget']!=(prediction<=cap):raise ValueError('Inconsistent baseline budget decision')
    result=estimate(load_specialist(),formula)
    if result is None or (result['extrapolation'] and not allow_extrapolation):return deepcopy(baseline)
    answer=deepcopy(baseline);p=result['prediction']
    answer.update(predicted_cells=p,estimated_within_budget=p<=cap,expert='power_exact_specialist',certified=False,
        specialist_scope='same-family interpolation' if not result['extrapolation'] else 'experimental low-shift extrapolation',
        extrapolation=result['extrapolation'],reason='Scoped affine estimate under the recorded synthesis flow; no hardware feasibility certification.',
        evidence='research/agent/power-exact-validation/exact-audit.json' if not result['extrapolation'] else 'research/agent/power-exact-specialist/outcome.json')
    return answer
