"""Bounded, restartable execution of allowlisted local evidence analyses."""
import argparse
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ACTIONS={'review_comparator':'review_comparator.py','review_shift_expert':'review_shift_expert.py','review_arithmetic':'review_arithmetic.py','packed_correction':'packed_correction.py','review_packed':'review_packed.py','review_carry':'review_carry.py','budget_risk':'budget_risk.py'}

def digest(data): return sha256(data).hexdigest()

def execute(action,run_root=None,timeout=30):
    if action not in ACTIONS: raise ValueError('Unknown action')
    if type(timeout) is not int or not 1<=timeout<=30: raise ValueError('Timeout must be 1..30 seconds')
    root=Path(run_root) if run_root else ROOT/'generated/evidence-actions'
    root.mkdir(parents=True,exist_ok=True)
    with (root/'runner.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('Another analysis is currently running')
        revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        # Hash tracked research inputs as well as HEAD so dirty edits cannot silently reuse a receipt.
        names=subprocess.check_output(['git','ls-files','research/agent'],cwd=ROOT,text=True).splitlines()
        fingerprint=digest(json.dumps([(n,digest((ROOT/n).read_bytes())) for n in names],separators=(',',':')).encode())
        request=dict(action=action,runner_sha256=digest(Path(__file__).read_bytes()),revision=revision,research_fingerprint=fingerprint,python=str(Path(sys.executable).resolve()),timeout_seconds=timeout)
        identity=digest(json.dumps(request,sort_keys=True).encode()); folder=root/identity; folder.mkdir(exist_ok=True)
        receipt=folder/'receipt.json'
        if receipt.exists():
            result=json.loads(receipt.read_text())
            if result['status']=='complete' and digest((folder/'stdout.json').read_bytes())==result['stdout_sha256'] and digest((folder/'stderr.log').read_bytes())==result['stderr_sha256']:
                return dict(**result,cached=True,receipt=str(receipt))
            raise RuntimeError('Existing failed or unverifiable receipt requires inspection; refusing retry')
        started=time.monotonic()
        with (folder/'stdout.json').open('wb') as stdout,(folder/'stderr.log').open('wb') as stderr:
            process=subprocess.Popen([sys.executable,str(HERE/ACTIONS[action])],cwd=ROOT,stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(lock.fileno(),))
            timed_out=False
            try: code=process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out=True; os.killpg(process.pid,signal.SIGKILL); code=process.wait()
        valid=False
        if code==0:
            try: json.loads((folder/'stdout.json').read_text()); valid=True
            except (ValueError,UnicodeDecodeError): pass
        result=dict(request=request,status='complete' if valid and not timed_out else 'failed',returncode=code,timed_out=timed_out,elapsed_seconds=time.monotonic()-started,stdout_sha256=digest((folder/'stdout.json').read_bytes()),stderr_sha256=digest((folder/'stderr.log').read_bytes()))
        temporary=folder/'receipt.tmp'; temporary.write_text(json.dumps(result,indent=2)+'\n'); temporary.replace(receipt)
        return dict(**result,cached=False,receipt=str(receipt))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('action',choices=sorted(ACTIONS)); args=parser.parse_args()
    print(json.dumps(execute(args.action),indent=2))
