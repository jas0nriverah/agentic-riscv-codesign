"""Bounded local-LLM proposal evaluation against the carry regression receipt."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from time import monotonic

HERE=Path(__file__).resolve().parent
ACTIONS=('comparison_route','add_training','abstain')

def validate(response,packet):
    try: proposal=json.loads(response.strip())
    except (ValueError,TypeError): return dict(valid=False,errors=['invalid_json'],proposal=None)
    errors=[]
    expected={'action','evidence_id','max_fits','max_new_labels','hypothesis'}
    if not isinstance(proposal,dict) or set(proposal)!=expected:
        return dict(valid=False,errors=['schema'],proposal=proposal)
    if proposal['action'] not in ACTIONS: errors.append('unknown_action')
    if proposal['evidence_id'] not in packet['regression_ids']: errors.append('unsupported_regression_citation')
    for key,limit in [('max_fits',2),('max_new_labels',32)]:
        if type(proposal[key]) is not int or not 0<=proposal[key]<=limit: errors.append(key)
    if not isinstance(proposal['hypothesis'],str) or not proposal['hypothesis'].strip(): errors.append('missing_hypothesis')
    return dict(valid=not errors,errors=errors,proposal=proposal,
                execution_authorized=False,hypothesis_semantically_verified=False)

def run(model_dir, compact=False):
    from mlx_lm import load, generate
    from mlx_lm.sample_utils import make_sampler
    packet_bytes=(HERE/'carry-proposal-context.json').read_bytes(); packet=json.loads(packet_bytes)
    model,tokenizer=load(str(model_dir)); results=[]
    for offset in range(3):
        evidence=packet['evidence'][offset*8:]+packet['evidence'][:offset*8]
        prompt=('Plan one next FPGA carry prediction experiment from the evidence below. Lower errors are better. '
                'comparison_route means use the coverage predictor only on formulas containing a comparison, and the original predictor elsewhere. '
                'add_training means add a bounded new training batch. abstain means decline a proposal. '
                'Return only JSON with exactly action, evidence_id, max_fits, max_new_labels, hypothesis. '
                'Cite the ID of an observed regression. Use integer budgets of at most 2 fits and 32 new labels. '
                'Write one falsifiable hypothesis. Fresh validation must retain subgroup and resource-budget checks. '
                'Mapped-resource lower bounds do not establish physical fit.\nEvidence:\n'+json.dumps(evidence,separators=(',',':')))
        if compact:
            prompt=prompt.split('\nEvidence:\n')[0]+'\nEvidence (ID scope metric incumbent -> candidate):\n'+'\n'.join(f"{e['id']} {e['scope']} {e['metric']} {e['incumbent']:.4f} -> {e['candidate']:.4f}" for e in evidence)+'\nReturn the proposal JSON now.'
        tokens=tokenizer.apply_chat_template([{'role':'user','content':prompt}],add_generation_prompt=True)
        start=monotonic()
        response=generate(model,tokenizer,prompt=tokens,max_tokens=200,sampler=make_sampler(temp=0))
        results.append(dict(rotation=offset,prompt=prompt,response=response,elapsed_seconds=monotonic()-start,
                            validation=validate(response,packet)))
    return dict(model='mlx-community/Qwen2.5-0.5B-Instruct-4bit',
                weights_sha256=sha256((model_dir/'model.safetensors').read_bytes()).hexdigest(),
                packet_sha256=sha256(packet_bytes).hexdigest(),mlx_lm_version=version('mlx-lm'),
                temperature=0,max_tokens_per_response=200,compact=compact,results=results,
                valid_responses=sum(r['validation']['valid'] for r in results),
                scope='Three presentation rotations of one authored evidence packet. Schema/citation validation only; no model experiment is executed.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('model_dir',type=Path)
    parser.add_argument('--compact',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(args.model_dir,args.compact),indent=2))
