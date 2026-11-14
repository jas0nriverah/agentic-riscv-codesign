"""Paired serial replay across four templates, with reversed execution order."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from time import monotonic

SCRIPT = Path(__file__).resolve()
INDICES = (0, 4, 8, 12)
LIMIT = 90


def worker(indices):
    from time_known_labels import ROOT, REVISION, git, runner, run_synthesis
    from zipfile import ZipFile
    import hashlib

    base = 'results/control-sharing-coverage-validation'
    manifest = json.loads(git('show', f'{REVISION}:{base}/raw-evidence-manifest.json'))
    archive = ROOT / base / manifest['archive']
    runner.configure_runner()
    with ZipFile(archive) as z, tempfile.TemporaryDirectory() as tmp:
        for i in indices:
            # Repeat every integrity check per case in both schedules.
            if hashlib.sha256(archive.read_bytes()).hexdigest() != manifest['archive_sha256']:
                raise ValueError('Archive hash differs')
            runner.validate()
            runner.point_freeze()
            original = json.loads(z.read(f'raw/labels/{i}/metrics.json'))
            tool = json.loads(git('show', f'{REVISION}:{base}/tools.json'))['yosys']
            result = run_synthesis(original['formula'], Path(tmp)/str(i), yosys=tool['path'], timeout=10)
            for key in ('tool', 'rtl_sha256', 'generic_cell_types', 'generic_logic_depth', 'ice40_cell_types'):
                if original[key] != result[key]:
                    raise ValueError(f'Case {i} differs on {key}')
            print(json.dumps([i, result['ice40_lut4_count']]))


def compare():
    start = monotonic()
    rows = []
    for mode, indices in [('fresh', INDICES), ('reused', INDICES),
                          ('reused', INDICES[::-1]), ('fresh', INDICES[::-1])]:
        batches = [[i] for i in indices] if mode == 'fresh' else [indices]
        run_start = monotonic()
        observed = []
        for batch in batches:
            remaining = LIMIT - (monotonic() - start)
            command = [sys.executable, str(SCRIPT), '--worker', *map(str, batch)]
            output = subprocess.check_output(command, timeout=max(0, remaining), text=True)
            observed.extend(json.loads(line) for line in output.splitlines())
        if [i for i, _ in observed] != list(indices):
            raise ValueError('Incomplete comparison')
        rows.append(dict(mode=mode, seconds=monotonic()-run_start, observations=observed))
    return dict(serial_wall_limit_seconds=LIMIT, elapsed_seconds=monotonic()-start,
                runs=rows, new_labels=0, fits=0)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        worker([int(i) for i in sys.argv[2:]])
    else:
        print(json.dumps(compare(), indent=2))
