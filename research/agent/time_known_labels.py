"""Time two already measured circuits in one process and verify archived results."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

from retrieve import ROOT, REVISION, git

sys.path.insert(0, str(ROOT/'scripts'))
import measure_control_sharing_coverage as runner
from isaforge.synthesis import run_synthesis


def timed(fn, *args, **kwargs):
    start = perf_counter()
    result = fn(*args, **kwargs)
    return result, perf_counter() - start


def main():
    base = 'results/control-sharing-coverage-validation'
    manifest = json.loads(git('show', f'{REVISION}:{base}/raw-evidence-manifest.json'))
    archive = ROOT/base/manifest['archive']
    if hashlib.sha256(archive.read_bytes()).hexdigest() != manifest['archive_sha256']:
        raise ValueError('Evidence archive differs')
    tool = json.loads(git('show', f'{REVISION}:{base}/tools.json'))['yosys']
    runner.configure_runner()
    _, validate_time = timed(runner.validate)
    _, freeze_time = timed(runner.point_freeze)
    samples = []
    with tempfile.TemporaryDirectory() as temp, ZipFile(archive) as evidence:
        for i in (0, 15):
            original = json.loads(evidence.read(f'raw/labels/{i}/metrics.json'))
            actual, duration = timed(run_synthesis, original['formula'], Path(temp)/str(i),
                                     yosys=tool['path'], timeout=10)
            keys = ['tool', 'rtl_sha256', 'generic_cell_types', 'generic_logic_depth', 'ice40_cell_types']
            if any(original[k] != actual[k] for k in keys):
                raise ValueError('Replay differs from archived result')
            samples.append(dict(index=i, measured_lut4=actual['ice40_lut4_count'],
                                synthesis_call_seconds=duration, verified_fields=keys))
    return dict(revision=REVISION, validation_seconds=validate_time, point_freeze_seconds=freeze_time,
                samples=samples, workers=1, fits=0, new_labels=0,
                scope='Serial warm-process diagnostic on two known circuits. Imports and archive authentication are outside the component timers.')


if __name__ == '__main__':
    print(json.dumps(main(), indent=2))
