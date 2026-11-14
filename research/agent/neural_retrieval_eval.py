"""CPU ONNX MiniLM retrieval evaluation on a frozen exported evidence corpus."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from time import monotonic
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HERE=Path(__file__).resolve().parent

def run(model_dir,corpus_path):
    raw=corpus_path.read_bytes(); corpus=json.loads(raw); passages=corpus['passages']
    tokenizer=Tokenizer.from_file(str(model_dir/'tokenizer.json'))
    tokenizer.no_truncation()
    truncated_passages=sum(len(e.ids)>256 for e in tokenizer.encode_batch([p['heading']+' '+p['text'] for p in passages]))
    tokenizer.enable_truncation(max_length=256); tokenizer.enable_padding()
    options=ort.SessionOptions(); options.intra_op_num_threads=2; options.inter_op_num_threads=1
    session=ort.InferenceSession(str(model_dir/'onnx/model.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
    input_names={i.name for i in session.get_inputs()}
    def encode(texts):
        vectors=[]
        for start in range(0,len(texts),8):
            encoded=tokenizer.encode_batch(texts[start:start+8])
            values={'input_ids':np.array([e.ids for e in encoded],dtype=np.int64),'attention_mask':np.array([e.attention_mask for e in encoded],dtype=np.int64),'token_type_ids':np.array([e.type_ids for e in encoded],dtype=np.int64)}
            hidden=session.run(None,{k:v for k,v in values.items() if k in input_names})[0]
            mask=values['attention_mask'][...,None]
            pooled=(hidden*mask).sum(axis=1)/mask.sum(axis=1)
            pooled/=np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-12)
            vectors.extend(pooled)
        return np.array(vectors)
    start=monotonic(); embeddings=encode([p['heading']+' '+p['text'] for p in passages]); results={}
    for group,filename in [('old_development','resource-retrieval-queries.json'),('new_authored','fusion-queries.json')]:
        queries=json.loads((HERE/filename).read_text()); qvectors=encode([q['query'] for q in queries]); cases=[]
        for q,vector in zip(queries,qvectors):
            scores=embeddings@vector; hits=[]; seen=set()
            for i in np.argsort(-scores,kind='stable'):
                p=passages[i]; key=(p['path'],p['heading'] if p['path'].startswith('research/agent/') else '')
                if key in seen: continue
                seen.add(key); hits.append(dict(**p,score=float(scores[i])))
                if len(hits)==3: break
            ranks=[i+1 for i,h in enumerate(hits) if h['path']=='research/agent/README.md' and h['heading']==q['heading']]
            cases.append(dict(**q,rank=ranks[0] if ranks else None,hits=hits))
        results[group]=dict(hit_at_3=sum(c['rank'] is not None for c in cases)/len(cases),mrr_at_3=sum(1/c['rank'] for c in cases if c['rank'])/len(cases),cases=cases)
    return dict(model='sentence-transformers/all-MiniLM-L6-v2',model_revision=(model_dir/'revision.txt').read_text().strip(),model_sha256=sha256((model_dir/'onnx/model.onnx').read_bytes()).hexdigest(),corpus_revision=corpus['revision'],corpus_sha256=sha256(raw).hexdigest(),onnxruntime=version('onnxruntime'),tokenizers=version('tokenizers'),passages=len(passages),truncated_passages=truncated_passages,pooling="attention-masked mean then L2 normalization",max_tokens=256,batch_size=8,cpu_threads=2,elapsed_seconds=monotonic()-start,results=results,scope='Retrospective authored-query comparison after prior retrieval failures; no external benchmark claim.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('model_dir',type=Path); p.add_argument('corpus',type=Path); a=p.parse_args()
    print(json.dumps(run(a.model_dir,a.corpus),indent=2))
