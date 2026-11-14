"""Opt-in local reranking: pinned files, one job, bounded candidates and timeout."""
import fcntl
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PIN=dict(revision='233902d25c440f23af6f7d6e94d2946bac0bee0a',
         model_sha256='5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a',
         tokenizer_sha256='d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66')


def verify_model(folder):
    if (folder/'revision.txt').read_text().strip()!=PIN['revision']:raise ValueError('Reranker revision mismatch')
    for name,key in [('onnx/model.onnx','model_sha256'),('tokenizer.json','tokenizer_sha256')]:
        if sha256((folder/name).read_bytes()).hexdigest()!=PIN[key]:raise ValueError('Reranker file hash mismatch')


def validate_result(result,candidates,source_hash,revision,question):
    if result['candidate_sha256']!=source_hash or result['corpus_revision']!=revision:raise ValueError('Reranker source mismatch')
    if result['model_sha256']!=PIN['model_sha256'] or result['model_revision']!=PIN['revision']:raise ValueError('Returned model mismatch')
    if len(result['cases'])!=1 or result['cases'][0]['query']!=question:raise ValueError('Returned query mismatch')
    hits=result['cases'][0]['hits']
    if len(hits)!=min(6,len(candidates)):raise ValueError('Invalid reranked result count')
    seen=set()
    for hit in hits:
        clean={k:v for k,v in hit.items() if k!='rerank_logit'}
        if clean not in candidates:raise ValueError('Reranker returned altered context')
        identity=json.dumps(clean,sort_keys=True)
        if identity in seen:raise ValueError('Duplicate reranked passage')
        seen.add(identity)
        score=hit['rerank_logit']
        if type(score) not in (int,float) or not math.isfinite(score):raise ValueError('Invalid reranking score')
    return hits


def rerank(question,candidates,revision):
    if not isinstance(question,str) or not 1<=len(question)<=4096:raise ValueError('Question must contain1..4096 characters')
    if not 1<=len(candidates)<=40:raise ValueError('Reranking requires1..40 candidates')
    model=ROOT/'generated/minilm-reranker'
    python=ROOT/'generated/proposal-llm/bin/python'
    if not python.is_file():raise RuntimeError('Optional local ONNX environment is missing')
    verify_model(model)
    work=ROOT/'generated/neural-context';work.mkdir(parents=True,exist_ok=True)
    with (work/'inference.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as e:raise RuntimeError('A neural context job is already running') from e
        with TemporaryDirectory(dir=work) as temp:
            path=Path(temp)/'candidates.json'
            payload=dict(revision=revision,depth=40,limit=40,cases=[dict(query=question,paths=[],headings=[],candidates=candidates)])
            raw=json.dumps(payload).encode()
            if len(raw)>2_000_000:raise ValueError('Candidate payload exceeds2MB')
            path.write_bytes(raw)
            result=subprocess.run([str(python),str(HERE/'rerank_holdout.py'),str(model),str(path)],capture_output=True,text=True,timeout=30,check=True,pass_fds=(lock.fileno(),))
            parsed=json.loads(result.stdout)
            hits=validate_result(parsed,candidates,sha256(raw).hexdigest(),revision,question)
            return dict(hits=hits,model_revision=PIN['revision'],model_sha256=PIN['model_sha256'],tokenizer_sha256=PIN['tokenizer_sha256'],pairs=parsed['pairs'],elapsed_seconds=parsed['elapsed_seconds'],cpu_threads=2,timeout_seconds=30,authority='retrieval_only_not_decision')
