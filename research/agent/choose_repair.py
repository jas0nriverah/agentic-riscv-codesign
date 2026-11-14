"""Score allowed repair actions with a local model under three order rotations."""
import argparse
import hashlib
import json
from pathlib import Path

from generate_iteration import HERE, MODEL, MODEL_REVISION

ACTIONS = [('unanimous', 'Increase the estimate only if every one of five measured neighbors predicts more area than the base.'),
           ('half_step', 'Apply half of the previous upward correction to reduce its magnitude.'),
           ('abstain', 'Stop exploring upward corrections.')]


def run(path, omit_feedback=False):
    import mlx.core as mx
    from mlx_lm import load

    feedback = json.loads((HERE/'iteration-feedback.json').read_text())
    failure, = feedback['feedback']
    model, tokenizer = load(str(path))
    answers = 'ABC'
    ids = [tokenizer.encode(s, add_special_tokens=False) for s in answers]
    if any(len(row) != 1 for row in ids):
        raise ValueError('Expected single-token response labels')
    trials = []
    for i in range(3):
        options = ACTIONS[i:] + ACTIONS[:i]
        prompt = (f"Development mean error improved, but {failure['name']} rose from "
                  f"{failure['reference']:.3f} to {failure['actual']:.3f} LUT4. "
                  "Current rule: when the median of five width-matched neighbors exceeds the base, "
                  "apply a 20% upward blend. Choose the next bounded experiment. Reply with its letter.\n"
                  + '\n'.join(f'{letter}. {description}' for letter, (_,description) in zip(answers,options)))
        if omit_feedback:
            prompt = 'Choose the next bounded experiment. Reply with its letter.\n' + '\n'.join(
                f'{letter}. {description}' for letter, (_, description) in zip(answers, options))
        tokens = tokenizer.apply_chat_template([{'role':'user','content':prompt}], add_generation_prompt=True)
        logits = model(mx.array([tokens]))[0,-1,[row[0] for row in ids]]
        scores = logits.astype(mx.float32).tolist()
        winner = options[scores.index(max(scores))][0]
        trials.append(dict(prompt=prompt, options=[name for name,_ in options], logits=scores, winner=winner))
    votes = {name:sum(r['winner']==name for r in trials) for name,_ in ACTIONS}
    chosen = next((name for name,n in votes.items() if n>=2), 'abstain')
    result = dict(model=MODEL, model_revision=MODEL_REVISION, weights_sha256=hashlib.sha256(
        (path/'model.safetensors').read_bytes()).hexdigest(), failure=failure, trials=trials,
        votes=votes, choice=chosen, rule='Majority of three cyclic orders, abstain for a three-way split.')
    if omit_feedback:
        result['failure'] = None
        result['control'] = 'Action descriptions only'
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model_dir',type=Path)
    parser.add_argument('--omit-feedback',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(args.model_dir,args.omit_feedback),indent=2))
