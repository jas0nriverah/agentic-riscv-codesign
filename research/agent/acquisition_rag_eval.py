"""Evaluate local planner choices with and without retrieved passages."""
import argparse
import json
from pathlib import Path
from statistics import mean
from generate_iteration import MODEL, MODEL_REVISION


def run(path, packets):
    import mlx.core as mx
    from mlx_lm import load

    model, tokenizer = load(str(path))
    labels = 'AB'
    encoded = [tokenizer.encode(c,add_special_tokens=False) for c in labels]
    assert all(len(t)==1 for t in encoded)
    results = []
    for task in packets['tasks']:
        counts = task['counts']
        costs = dict(diverse=counts['diverse'], random=mean(v for k,v in counts.items() if k!='diverse'))
        for method, passages in task['context'].items():
            context = '\n'.join(p['text'] for p in passages)
            for ordering in [('diverse','random'),('random','diverse')]:
                for letters in ('AB','BA'):
                    options = '\n'.join(f'{c}. {a}' for c,a in zip(letters,ordering))
                    prompt = f"{context}\n{task['question']} Reply with the letter only.\n{options}"
                    tokens = tokenizer.apply_chat_template([dict(role='user',content=prompt)],add_generation_prompt=True)
                    logits = model(mx.array([tokens]))[0,-1,[t[0] for t in encoded]].astype(mx.float32).tolist()
                    action = ordering[letters.index(labels[logits.index(max(logits))])]
                    results.append(dict(cap=task['cap'], method=method, ordering=ordering, letters=letters,
                                        logits=logits,action=action, regret=costs[action]-min(costs.values())))
    summary = {}
    for method in ('none','lexical','hybrid'):
        regrets=[r['regret'] for r in results if r['method']==method]
        summary[method]=dict(optimal=sum(v==0 for v in regrets), count=len(regrets), mean_excess_false_accepts=mean(regrets))
    return dict(model=MODEL, model_revision=MODEL_REVISION, summary=summary,trials=results)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model_dir',type=Path)
    parser.add_argument('packets',type=Path)
    args=parser.parse_args()
    print(json.dumps(run(args.model_dir,json.loads(args.packets.read_text())),indent=2))
