"""Cross-encoder reranking of a fixed fusion candidate set, with recall ceilings."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from time import monotonic
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

def run(model_dir,candidate_file):
    raw=candidate_file.read_bytes(); source=json.loads(raw)
    tokenizer=Tokenizer.from_file(str(model_dir/'tokenizer.json')); tokenizer.enable_truncation(max_length=512); tokenizer.enable_padding()
    options=ort.SessionOptions(); options.intra_op_num_threads=2; options.inter_op_num_threads=1
    model=ort.InferenceSession(str(model_dir/'onnx/model.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
    inputs={i.name for i in model.get_inputs()}; cases=[]; start=monotonic(); pairs=0
    for case in source['cases']:
        candidates=case['candidates']; scores=[]
        for i in range(0,len(candidates),8):
            encoded=tokenizer.encode_batch([(case['query'],h['heading']+' '+h['text']) for h in candidates[i:i+8]])
            arrays={'input_ids':np.array([e.ids for e in encoded],dtype=np.int64),'attention_mask':np.array([e.attention_mask for e in encoded],dtype=np.int64),'token_type_ids':np.array([e.type_ids for e in encoded],dtype=np.int64)}
            logits=model.run(None,{k:v for k,v in arrays.items() if k in inputs})[0]
            scores.extend(logits.reshape(-1).tolist()); pairs+=len(encoded)
        order=np.argsort(-np.array(scores),kind='stable'); hits=[dict(**candidates[i],rerank_logit=scores[i]) for i in order[:3]]
        def relevant(h): return h['path']=='research/agent/README.md' and h['heading']==case['heading']
        ranks=[i+1 for i,h in enumerate(hits) if relevant(h)]
        cases.append(dict(query=case['query'],heading=case['heading'],group=case['group'],candidate_has_target=any(relevant(h) for h in candidates),rank=ranks[0] if ranks else None,hits=hits))
    summary={}
    for group in ('old_development','new_authored'):
        subset=[c for c in cases if c['group']==group]
        summary[group]=dict(hit_at_3=sum(c['rank'] is not None for c in subset)/len(subset),mrr_at_3=sum(1/c['rank'] for c in subset if c['rank'])/len(subset),candidate_recall=sum(c['candidate_has_target'] for c in subset)/len(subset))
    return dict(model='cross-encoder/ms-marco-MiniLM-L6-v2',model_revision=(model_dir/'revision.txt').read_text().strip(),model_sha256=sha256((model_dir/'onnx/model.onnx').read_bytes()).hexdigest(),candidate_sha256=sha256(raw).hexdigest(),corpus_revision=source['revision'],onnxruntime=version('onnxruntime'),tokenizers=version('tokenizers'),elapsed_seconds=monotonic()-start,pairs=pairs,cpu_threads=2,max_tokens=512,summary=summary,cases=cases,candidate_depth=source.get('depth',10),candidate_limit=source.get('limit',20),scope='Retrospective authored-query reranking of the declared fixed candidate pool. No hardware model changes.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('model',type=Path); p.add_argument('candidates',type=Path); a=p.parse_args()
    print(json.dumps(run(a.model,a.candidates),indent=2))
