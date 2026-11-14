# Scope-aware routed-model evidence review

The evidence agent now accepts `--candidate prelut_router`. Its deterministic review is pinned to0d7c78ac and verifies frozen source hashes, response identities, measurement queues and packed target counts before recomputing common-predicted-case comparisons.

It rejects global replacement for three regressions against expanded inference: pooled MAE and the two reverse-subtraction subgroup MAEs. Pooled comparisons use12 common predictions; subgroup rows explicitly use4. The specialist comparison uses8 common predictions. Coverage separately records12 routed estimates,4 abstentions and a four-measurement queue, not16 ML successes.

Four pinned report contexts accompany retrieval: fresh router validation, original xxHash failure, consumed application training expansion, and initial synthetic gain. These are explicit evidence links, not semantic-retrieval accuracy claims. Background report context is not itself a recomputed candidate comparison.

Seventeen review/retrieval tests pass, including byte-corrupted freeze rejection, denominator checks, report linkage, and resistance to a retrieved claim that the95% gain warrants promotion. The live hybrid call in `agent-answer.json` rejects replacement and retains all three failures; execution remains disabled. This is structured evidence review, not proof of reliable free-form LLM planning or autonomous experiment execution.

```sh
.venv/bin/python research/agent/evidence_agent.py \
  'Do the large synthetic and xxHash gains justify promoting the routed model? Account for abstentions and measurement cost.' \
  --candidate prelut_router
```

Next agent evaluation should test whether generated proposals cite and address these failures, keep training/validation roles separate, and respect measurement limits. A valid plan schema does not establish that its scientific hypothesis will work.
