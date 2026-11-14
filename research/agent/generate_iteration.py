"""Generate a bounded proposal locally using the previous controller feedback."""
import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path
from time import monotonic

HERE = Path(__file__).resolve().parent
MODEL = 'mlx-community/Qwen2.5-0.5B-Instruct-4bit'
MODEL_REVISION = 'a5339a4131f135d0fdc6a5c8b5bbed2753bbe0f3'
CHOICES = ('unanimous', 'half_step', 'abstain')


def generate(model_dir):
    from mlx_lm import generate as complete, load
    from mlx_lm.sample_utils import make_sampler

    feedback = json.loads((HERE/'iteration-feedback.json').read_text())
    failed, = feedback['feedback']
    prompt = (
        'You are planning a RISC-V FPGA area estimation experiment. '
        'The prior policy increases a base estimate using the median of five '
        'width-matched, size-adjusted measured neighbors, with 20% blend weight. '
        'It preserves hardware cap decisions. Its development mean and tail passed. '
        f"The failed criterion is {failed['name']}. Candidate error {failed['actual']:.3f}, "
        f"base error {failed['reference']:.3f}. Lower is better. "
        'Pick one next experiment. unanimous means allow an increase only when all five '
        'adjusted neighbors exceed the base estimate. half_step means halve every upward correction. '
        'abstain means stop. Reply with just a JSON object containing choice, failed_metric, '
        'and hypothesis. Copy the failed criterion exactly into failed_metric. '
        'Write a one-sentence falsifiable hypothesis. No additional keys.'
    )
    model, tokenizer = load(str(model_dir))
    tokens = tokenizer.apply_chat_template([{'role':'user','content':prompt}], add_generation_prompt=True)
    start = monotonic()
    response = complete(model, tokenizer, prompt=tokens, max_tokens=150, sampler=make_sampler(temp=0))
    elapsed = monotonic()-start
    try:
        parsed = json.loads(response.strip())
    except ValueError:
        parsed = None
    valid = (isinstance(parsed, dict) and set(parsed)=={'choice','failed_metric','hypothesis'}
             and parsed['choice'] in CHOICES and parsed['failed_metric']==failed['name']
             and isinstance(parsed['hypothesis'],str) and bool(parsed['hypothesis'].strip()))
    return dict(model=MODEL, download_revision=MODEL_REVISION,
                weights_sha256=hashlib.sha256((model_dir/'model.safetensors').read_bytes()).hexdigest(),
                mlx_lm_version=version('mlx-lm'), prompt=prompt, response=response,
                elapsed_generation_seconds=elapsed, validation_passed=valid,
                executable_choice=parsed['choice'] if valid else None,
                generation_attempts=1, temperature=0, max_tokens=150)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model_dir',type=Path)
    print(json.dumps(generate(parser.parse_args().model_dir),indent=2))
