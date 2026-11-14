# Numerical evidence queries for the agent

The explicit query API answers the three questions the local0.5B model failed without relying on generated arithmetic or scope judgments. It operates on a full, revision-pinned, recomputed review and returns evidence IDs, source paths and denominators.

| Query | Verified result |
|---|---|
| Paired bit-feature boundary cap64 errors | 2 in each of3 seeds; no pooling |
| Uniform ensemble recorded nonregression gate | Failed; all21 regression IDs returned |
| Decomposition independent validation | Not established; consumed-development scope |

Example: `python research/agent/evidence_facts.py paired-feature-seeds metrics --panel commuted-add-boundary --group pooled --metric cap64_false_accept`.

Unknown experiment/metric IDs fail without fallback. Gate and scope queries prohibit panel filters, so passing a convenient subset cannot masquerade as a whole-experiment result. Compacted reviews are rejected because they omit nonregressions. The gate checks its complete regression count against the recomputed review. The Python function expects an internally verified review; it is not an authentication boundary for arbitrary caller-supplied dictionaries. CLI calls construct that review internally.

Three tests and three real CLI calls confirm these results, invalid-query rejection and incomplete/tampered gate handling. `examples.json` preserves the CLI outputs. This demonstrates correct typed evidence lookup, not natural-language understanding, learned retrieval or autonomous scientific judgment. A language model may propose query arguments, but cannot change the returned facts or gain execution authority. No new model fits, downloads or synthesis.
