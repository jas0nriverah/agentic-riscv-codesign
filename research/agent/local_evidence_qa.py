"""Six bounded local generations; evidence QA, not autonomous planning."""
import json
from pathlib import Path
from hashlib import sha256
from time import monotonic
HERE=Path(__file__).resolve().parent;OUT=HERE/'local-evidence-qa'

def check(text,expected):
    try:value=json.loads(text)
    except (ValueError,TypeError):return dict(valid_json=False,correct=False)
    valid=isinstance(value,dict) and set(value)=={'answer'}
    return dict(valid_json=valid,correct=valid and type(value['answer']) is type(expected) and value['answer']==expected)

def prepare():
    from review_model_followups import review
    from compact_model_review import compact
    r=compact(review());cases=[
        ('budget','How many cap64 false acceptances did the bit-descriptor model have in EACH of the three paired-seed boundary runs? Return an integer.',2,[e for e in r['evidence'] if e['experiment']=='paired-feature-seeds']),
        ('ensemble','Did the uniform seed ensemble pass every declared subgroup and tail nonregression check? Return a JSON boolean.',False,[e for e in r['evidence'] if e['experiment']=='seed-ensemble-audit']),
        ('decomposition','Does the evidence establish independent validation of mapped-resource decomposition? Return a JSON boolean.',False,[e for e in r['evidence'] if e['experiment']=='mapped-decomposition-trial'])]
    prompts=[]
    for name,question,expected,subset in cases:
        for arm,evidence in [('all_regressions',r['evidence']),('task_scoped',subset)]:
            prompt='Answer using only the evidence below. Return exactly one JSON object with one field named answer, no Markdown or commentary.\n'+question+'\nEvidence:\n'+json.dumps(evidence,separators=(',',':'))
            prompts.append(dict(case=name,arm=arm,prompt=prompt,expected=expected))
    OUT.mkdir(exist_ok=True)
    with (OUT/'protocol.json').open('x') as f:json.dump(dict(revision=r['revision'],max_tokens=96,temperature=0,attempts=1,prompts=prompts,scope='Three authored questions on consumed evidence; task-scoped filtering uses explicit experiment identity, not learned retrieval. No general QA or planning claim.'),f,indent=2);f.write('\n')

def run(model_dir):
    from mlx_lm import load,generate
    from mlx_lm.sample_utils import make_sampler
    from importlib.metadata import version
    raw=(OUT/'protocol.json').read_bytes();p=json.loads(raw);model,tok=load(str(model_dir));results=[]
    for item in p['prompts']:
        tokens=tok.apply_chat_template([{'role':'user','content':item['prompt']}],add_generation_prompt=True)
        start=monotonic();response=generate(model,tok,prompt=tokens,max_tokens=p['max_tokens'],sampler=make_sampler(temp=0))
        row=dict(case=item['case'],arm=item['arm'],response=response,prompt_tokens=len(tokens),elapsed_seconds=monotonic()-start,**check(response,item['expected']));results.append(row);print(row,flush=True)
    with (OUT/'outcome.json').open('x') as f:json.dump(dict(protocol_sha256=sha256(raw).hexdigest(),weights_sha256=sha256((model_dir/'model.safetensors').read_bytes()).hexdigest(),model='mlx-community/Qwen2.5-0.5B-Instruct-4bit',mlx_lm_version=version('mlx-lm'),results=results,execution_authorized=False),f,indent=2);f.write('\n')
if __name__=='__main__':
    import sys
    if sys.argv[1]=='prepare':prepare()
    else:run(Path(sys.argv[2]))
