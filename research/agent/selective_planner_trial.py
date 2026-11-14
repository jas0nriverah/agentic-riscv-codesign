"""Two bounded local generations: full contract versus controller-owned evidence."""
import copy
import json
from hashlib import sha256
from pathlib import Path
from time import monotonic
from importlib.metadata import version
from experiment_contract import validate

HERE=Path(__file__).resolve().parent
DECISION={'action','hypothesis','intervention'}

def evaluate(response,arm,template,review):
    try: p=json.loads(response)
    except (ValueError,TypeError): return {'valid':False,'errors':['invalid_json'],'execution_authorized':False}
    if arm=='controller_scaffold':
        if not isinstance(p,dict) or set(p)!=DECISION:
            return {'valid':False,'errors':['decision_schema'],'execution_authorized':False}
        assembled=copy.deepcopy(template);assembled.update(p)
        if p['action']=='abstain':assembled['budget']={k:0 for k in assembled['budget']}
        p=assembled
    return dict(validate(p,review),proposal=p)

def prepare():
    from prelut_router_proposal import draft
    review,template=draft()
    template['hypothesis']='';template['intervention']='';template['action']=''
    evidence={k:review[k] for k in ('candidate','regression_ids','coverage')}
    evidence['regressions']=[e for e in review['evidence'] if e['regression']]
    common=('Propose one falsifiable next experiment for FPGA area prediction. The router worsened common-case MAE and two subgroups. '
            'Do not claim promotion or new independent application validation. Use only consumed training evidence; freeze before 16 fresh labels. '
            'At most two fits and one worker. Keep abstentions explicit and test accuracy, both error tails and all hardware budget mistakes. '
            'Allowed actions: change_router, change_features, add_training, abstain. Return only JSON, no Markdown.\nEvidence:\n'+json.dumps(evidence))
    prompts={
        'full_contract':common+'\nFill this complete JSON contract. Copy evidence and bounds exactly; fill action, hypothesis, intervention:\n'+json.dumps(template),
        'controller_scaffold':common+'\nThe controller copies and checks evidence and fixes the budget and validation contract. Return exactly three string fields: action, hypothesis, intervention. Do not repeat evidence or add fields.'}
    return dict(review=review,template=template,prompts=prompts,max_tokens=1024,temperature=0,attempts_per_arm=1,
                scope='One retrospective packet, two different output tasks. Contract validity is not scientific quality or model improvement.')

def run(folder,model_dir):
    from mlx_lm import load,generate
    from mlx_lm.sample_utils import make_sampler
    raw=(folder/'protocol.json').read_bytes();protocol=json.loads(raw)
    model,tok=load(str(model_dir));rows=[]
    for arm,prompt in protocol['prompts'].items():
        tokens=tok.apply_chat_template([{'role':'user','content':prompt}],add_generation_prompt=True)
        start=monotonic()
        response=generate(model,tok,prompt=tokens,max_tokens=protocol['max_tokens'],sampler=make_sampler(temp=0))
        rows.append(dict(arm=arm,response=response,elapsed_seconds=monotonic()-start,
            validation=evaluate(response,arm,protocol['template'],protocol['review'])))
    result=dict(protocol_sha256=sha256(raw).hexdigest(),weights_sha256=sha256((model_dir/'model.safetensors').read_bytes()).hexdigest(),
                model='mlx-community/Qwen2.5-0.5B-Instruct-4bit',mlx_lm_version=version('mlx-lm'),results=rows,
                execution_authorized=False)
    with (folder/'outcome.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')

if __name__=='__main__':
    import sys
    folder=HERE/'selective-planner-trial'
    if sys.argv[1]=='prepare':
        folder.mkdir(exist_ok=True)
        with (folder/'protocol.json').open('x') as f:json.dump(prepare(),f,indent=2);f.write('\n')
    else:run(folder,Path(sys.argv[2]))
