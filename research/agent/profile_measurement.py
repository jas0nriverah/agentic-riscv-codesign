"""Attribute archived worker time to tool-reported runs on completed labels."""
import hashlib
import json
import re
from pathlib import Path
from statistics import mean, median
from zipfile import ZipFile

from boundary_proposal import propose
from retrieve import git, REVISION, ROOT


def profile(folder):
    path = 'results/control-sharing-coverage-' + folder
    manifest = json.loads(git('show', f'{REVISION}:{path}/raw-evidence-manifest.json'))
    archive = ROOT / path / manifest['archive']
    if hashlib.sha256(archive.read_bytes()).hexdigest() != manifest['archive_sha256']:
        raise ValueError('Archive differs from the pinned manifest')
    completion = json.loads(git('show', f'{REVISION}:{path}/completion.json'))
    rows = []
    with ZipFile(archive) as logs:
        for job in completion['native_worker_jobs']:
            if job['stage'] != 'label' or job['returncode'] != 0:
                continue
            times = {}
            for stage in ('generic', 'ice40'):
                log = logs.read(f"raw/labels/{job['index']}/{stage}.log").decode()
                match = re.findall(r'^End of script\. Logfile hash: [^,]+, time: ([\d.]+)s,', log, re.M)
                if len(match) != 1:
                    raise ValueError('Missing or ambiguous Yosys time')
                times[stage] = float(match[0])
            worker = job['native_elapsed_seconds']
            rows.append(dict(index=job['index'], worker=worker, **times,
                             outside_reported_times=worker-sum(times.values())))
    if len(rows) != completion['label_count']:
        raise ValueError('Completed-label count differs')
    return rows


def main():
    train, fresh = profile('data'), profile('validation')
    decision = propose()
    if decision['status'] != 'budget_forecast_exceeded':
        raise ValueError('Missing cost projection')
    estimates = {}
    for key, estimator in [('mean', mean), ('median', median)]:
        # Hypothetical best case: retain all observed pre-label and proof time.
        # Replace just fresh label worker time by tool-reported time.
        count = decision['fresh_labels_forecast']
        fixed = decision['forecast_worker_seconds'][key] - count*estimator(r['worker'] for r in fresh)
        estimates[key] = fixed + count*estimator(r['generic']+r['ice40'] for r in fresh)
    return dict(revision=REVISION, unit='seconds', training=train, fresh=fresh,
                hypothetical_forecast_eliminating_all_fresh_label_residual=estimates)


if __name__ == '__main__':
    print(json.dumps(main(), indent=2))
