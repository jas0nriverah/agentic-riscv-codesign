"""Time-cutoff replay of a local planner choosing a template calibration policy."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from statistics import mean
from generate_iteration import MODEL, MODEL_REVISION

PRIOR = '8b75b4613fc9947f10757f8339660e5cfaba1069'
SCORING = '44e0f271'
ROOT = Path(__file__).resolve().parents[2]


def load_record(revision, name):
    return json.loads(subprocess.check_output(['git','show',f'{revision}:research/agent/{name}'],cwd=ROOT))


def run(path):
    import mlx.core as mx
    from mlx_lm import load
    model, tokenizer = load(str(path))
    letters = 'AB'
    tokens = [tokenizer.encode(c,add_special_tokens=False) for c in letters]
    assert all(len(t)==1 for t in tokens)
    prior = load_record(PRIOR,'residual-support.json')
    trials = []
    for template, scores in prior['templates'].items():
        question = (f'For four new parameter values of {template}, choose the policy expected to minimize '
                    'mean absolute LUT4 error. Both policies preserve incumbent budget decisions.')
        history = (f" Earlier disjoint-parameter evaluation in this template measured mean absolute "
                   f"error {scores['base']['mae']:.3f} for the original forest and "
                   f"{scores['adjusted']['mae']:.3f} after median residual calibration.")
        for arm in ('question_only','prior_record'):
            for order in [('base','adjusted'),('adjusted','base')]:
                for label_order in ('AB','BA'):
                    descriptions = {'base':'Use original forest estimate.', 'adjusted':'Apply median residual calibration.'}
                    prompt = question + (history if arm=='prior_record' else '') + '\nReply with one letter.\n' + '\n'.join(
                        f'{c}. {descriptions[a]}' for c,a in zip(label_order,order))
                    ids = tokenizer.apply_chat_template([dict(role='user',content=prompt)],add_generation_prompt=True)
                    logits = model(mx.array([ids]))[0,-1,[t[0] for t in tokens]].astype(mx.float32).tolist()
                    action = order[label_order.index(letters[logits.index(max(logits))])]
                    trials.append(dict(template=template,arm=arm,prompt=prompt,order=order,letters=label_order,
                                       logits=logits,action=action))
    # Load score records only after all choices have been generated.
    freeze=load_record(SCORING,'calibration-gate-pilot/freeze.json')
    outcome=load_record(SCORING,'calibration-gate-pilot/outcome.json')
    costs={}
    for t in prior['templates']:
        idx=[i for i,name in enumerate(freeze['templates']) if name==t]
        assert len(idx)==4
        costs[t]={a:mean(abs(freeze[a][i]-outcome['labels'][i]) for i in idx) for a in ('base','adjusted')}
    for row in trials:
        values=costs[row['template']]
        row['mae']=values[row['action']]
        row['regret']=row['mae']-min(values.values())
    return dict(model=MODEL,model_revision=MODEL_REVISION,
                weights_sha256=hashlib.sha256((path/'model.safetensors').read_bytes()).hexdigest(),
                evidence_revision=PRIOR,score_revision=SCORING,costs=costs,trials=trials,
                summary={a:dict(optimal=sum(r['regret']==0 for r in trials if r['arm']==a),
                                mean_mae=mean(r['mae'] for r in trials if r['arm']==a),
                                mean_regret=mean(r['regret'] for r in trials if r['arm']==a))
                         for a in ('question_only','prior_record')})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model_dir',type=Path)
    print(json.dumps(run(parser.parse_args().model_dir),indent=2))
