"""Report abstention coverage separately from conditional predictive error."""
from hashlib import sha256
import json
from pathlib import Path
import joblib
from prelut_selective_inference import infer

HERE=Path(__file__).resolve().parent

def replay():
    source=HERE/'prelut-fresh-validation/models.joblib';model=joblib.load(source);result={}
    for panel in ['prelut-fresh-validation','prelut-composition-validation','xxhash-application']:
        folder=HERE/panel;f=json.loads((folder/'packed-freeze.json').read_text());y=json.loads((folder/'outcome.json').read_text())['packed_labels']
        if panel=='xxhash-application':
            lookup={r['formula']:r['features'] for r in json.loads((folder/'coverage.json').read_text())['rows']}
            vectors=[lookup[form] for form in f['formulas']]
        else:vectors=f['features']
        responses=[infer(model,v,64) for v in vectors]
        predicted=[i for i,r in enumerate(responses) if r['status']=='estimate_only'];abstained=[i for i,r in enumerate(responses) if r['status']=='requires_measurement']
        selected=sorted(abstained,key=lambda i:sha256(f['formulas'][i].encode()).hexdigest())[:4]
        errors=[abs(responses[i]['predicted_cells']-y[i]) for i in predicted]
        capmetrics={}
        for cap in [32,64,128]:
            capmetrics[cap]=dict(predicted_false_accept=sum(responses[i]['predicted_cells']<=cap<y[i] for i in predicted),predicted_false_reject=sum(y[i]<=cap<responses[i]['predicted_cells'] for i in predicted)) if predicted else dict(predicted_false_accept=None,predicted_false_reject=None)
        result[panel]=dict(total=len(y),predicted_count=len(predicted),abstained_count=len(abstained),prediction_coverage=len(predicted)/len(y),
            conditional_mae=sum(errors)/len(errors) if errors else None,conditional_budget_errors=capmetrics,
            four_measurement_reveal=dict(selected_formulas=[f['formulas'][i] for i in selected],measurements=len(selected),unresolved=len(abstained)-len(selected),estimated_or_measured_count=len(predicted)+len(selected)),
            responses=responses,source_sha256={n:sha256((folder/n).read_bytes()).hexdigest() for n in ['packed-freeze.json','outcome.json']})
    coverage=json.loads((HERE/'xxhash-application/coverage.json').read_text())
    full=[infer(model,r['features'],64) for r in coverage['rows']]
    return dict(scope='Post-hoc selective workflow on consumed panels. Abstention is not a correct prediction; conditional error excludes unresolved cases and measurement reveals use archived labels, not new jobs.',
                model_sha256=sha256(source.read_bytes()).hexdigest(),implementation_sha256=sha256((HERE/'prelut_selective_inference.py').read_bytes()).hexdigest(),
                panels=result,xxhash_complete_pool=dict(total=len(full),requires_measurement=sum(r['status']=='requires_measurement' for r in full),unresolved_with_four_measurements=max(0,sum(r['status']=='requires_measurement' for r in full)-4)))

if __name__=='__main__':print(json.dumps(replay(),indent=2))
