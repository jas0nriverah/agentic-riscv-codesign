"""Cross choice order with letter assignment on two historical failures."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from choose_repair import ACTIONS, HERE, MODEL, MODEL_REVISION


def run(path):
    import mlx.core as mx
    from mlx_lm import load

    model, tokenizer = load(str(path))
    labels = 'ABC'
    encoded = [tokenizer.encode(label, add_special_tokens=False) for label in labels]
    if any(len(tokens) != 1 for tokens in encoded):
        raise ValueError('Expected single-token labels')
    packets = []
    for filename in ('width-transfer.json', 'upward-transfer.json'):
        panel = json.loads((HERE/filename).read_text())['panels']['research-baselines']
        description = 'two-sided width correction' if filename.startswith('width') else 'upward-only width correction'
        packets.append((filename, f"The {description} changed synthetic-panel mean absolute error "
                        f"from {panel['base']['pooled_mae']:.3f} to {panel['width']['pooled_mae']:.3f} LUT4."))
    output = {}
    for name, evidence in packets + [('control','')]:
        rows = []
        for i in range(3):
            options = ACTIONS[i:] + ACTIONS[:i]
            for j in range(3):
                letters = labels[j:] + labels[:j]
                prompt = (evidence + '\nChoose the next bounded experiment. Reply with its letter.\n'
                          + '\n'.join(f'{letter}. {action[1]}' for letter, action in zip(letters,options)))
                tokens = tokenizer.apply_chat_template([dict(role='user', content=prompt)], add_generation_prompt=True)
                logits = model(mx.array([tokens]))[0,-1,[t[0] for t in encoded]].astype(mx.float32).tolist()
                letter = labels[logits.index(max(logits))]
                position = letters.index(letter)
                rows.append(dict(letters=letters, actions=[a[0] for a in options], logits_ABC=logits,
                                 letter=letter, position=position+1, action=options[position][0]))
        output[name] = dict(evidence=evidence, trials=rows, counts={
            key:dict(Counter(row[key] for row in rows)) for key in ('letter','position','action')})
    return dict(model=MODEL, revision=MODEL_REVISION, weights_sha256=hashlib.sha256(
        (path/'model.safetensors').read_bytes()).hexdigest(), packets=output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model_dir', type=Path)
    print(json.dumps(run(parser.parse_args().model_dir),indent=2))
