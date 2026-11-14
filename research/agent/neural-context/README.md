# Optional neural evidence retrieval

Run the evidence agent with `--retrieval neural` to rerank40 nested hybrid-search candidates with the pinned local cross-encoder, retain six passages, and expand up to two linked experiment reports. The normal hybrid default is unchanged.

```sh
.venv/bin/python research/agent/evidence_agent.py \
  'Does the comparator gain justify promotion?' \
  --candidate comparator_coverage --retrieval neural
```

Requires the existing optional ONNX environment at `generated/proposal-llm` and model assets at `generated/minilm-reranker`; no download, installation or paid inference occurs automatically. Model revision, ONNX bytes and tokenizer bytes must match the pinned hashes. Missing files or dependencies fail explicitly.

| Bound / invariant | Enforcement |
|---|---|
| Inference | At most40 pairs, two CPU threads,30-second child timeout |
| Concurrency | Nonblocking process lock; one neural-context job |
| Inputs | Question≤4096 characters, serialized candidate payload≤2MB |
| Context | Six returned source passages; at most two linked reports and16,000 added characters |
| Provenance | Returned passages must exactly match candidates; finite scores and no duplicates |
| Authority | Candidate-specific deterministic review decides; search and links are supporting context only |
| Failure | Error propagates; no silent fallback, retry, execution or promotion |

The corpus is pinned to the candidate review revision. Neural mode uses the tested depth40/top6 settings and nested reports. No natural-language candidate routing or generated answer synthesis is added. Retrieved text does not authorize training, purchases or hardware decisions.

Fresh authored-query evaluation improved complete fact presence4/6→5/6; one structural question remains a ranking failure. This supports an opt-in experiment, not a claim of general RAG accuracy. The live comparator query in `../neural-agent-check.json` retains all three measured regression endpoints and rejects global replacement.

Twelve tests cover result/source integrity, model revision, nonfinite scores, compute bounds, timeout lock cleanup, decision authority and existing context behavior. The timeout test injects a subprocess timeout; it does not claim a real30-second hang was induced. No hardware model changed.
