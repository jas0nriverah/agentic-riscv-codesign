"""Matched local generation on measured numeric comparisons, two citation formats."""
import argparse
import hashlib
import json
from pathlib import Path
from time import monotonic

from generate_iteration import HERE, MODEL, MODEL_REVISION


def cases():
    rows = json.loads((HERE / 'width-context.json').read_text())['evidence']
    items = {r['id']: r for r in rows}
    # Two distinct regressions and one clean packet. Each has three alternatives.
    return {name: [items[i] for i in ids] for name, ids in {
        'development_tail': ['E3', 'E1', 'E2'],
        'synthetic_mean': ['E5', 'E4', 'E6'],
        'no_regression': ['E7', 'E8', 'E9'],
    }.items()}


def run(model_dir):
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(str(model_dir))
    results = []
    for name, rows in cases().items():
        for offset in range(3):
            ordered = rows[offset:] + rows[:offset]
            for mode in ('id', 'metric'):
                lines, targets = [], []
                for r in ordered:
                    metric = r['scope'].replace(' ', '_') + '/' + r['metric']
                    token = r['id'] if mode == 'id' else metric
                    lines.append(f"{token} | {r['incumbent']:.5f} | {r['candidate']:.5f}")
                    if r['candidate'] > r['incumbent']:
                        targets.append(token)
                if len(targets) > 1:
                    raise ValueError('Ambiguous packet')
                expected = next(iter(targets), 'NONE')
                prompt = ('Which row has higher error for the candidate than the incumbent? '
                          'Equal values pass. Output only its row label, or NONE if all pass.\n'
                          'row label | incumbent error | candidate error\n' + '\n'.join(lines))
                tokens = tokenizer.apply_chat_template([dict(role='user', content=prompt)], add_generation_prompt=True)
                start = monotonic()
                response = generate(model, tokenizer, prompt=tokens, max_tokens=48, sampler=make_sampler(temp=0))
                results.append(dict(case=name, rotation=offset, mode=mode, prompt=prompt, expected=expected,
                                    response=response, correct=response.strip() == expected,
                                    elapsed_seconds=monotonic()-start))
    return dict(model=MODEL, revision=MODEL_REVISION, sha256=hashlib.sha256(
        (model_dir/'model.safetensors').read_bytes()).hexdigest(), trials=results,
        exact_by_mode={m:sum(r['correct'] for r in results if r['mode']==m) for m in ('id','metric')})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model_dir', type=Path)
    print(json.dumps(run(parser.parse_args().model_dir), indent=2))
