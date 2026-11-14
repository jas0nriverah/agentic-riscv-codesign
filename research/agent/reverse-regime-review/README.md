# Evidence-agent update: failed carry-regime hypothesis

The read-only agent now supports `--candidate reverse_regime`. Its deterministic review is pinned to7eeab026, verifies model/development hashes and archived packed labels, and recomputes all metrics against **both** references. It preserves six regressions and rejects global replacement even when asked about the exact training fit. Retrieved prose cannot authorize execution.

| Reference | Retained failures |
|---|---|
| Coverage forest | Right-shift subgroup; worst overprediction |
| Prior expert | Pooled MAE; left-shift subgroup; worst underprediction; cap32 false acceptance |

`agent-answer.json` records an actual hybrid retrieval/review invocation and its linked frozen report. This verifies integration for one question, not general answer quality or successful autonomous planning. Six review tests pass, including altered implementation rejection and the existing comparator review.

## Netlist diagnosis

`netlist-diagnosis.json` reads the consumed boundary-test archives without new synthesis. The left-shift29 case still contains one mapped carry cell and two packed carry-enabled cells; the proposed threshold therefore activates before the carry chain disappears. The right-shift28/29/31 cases contain zero carry cells but28/29/29 mapped LUTs and30/31/31 packed cells. Their irregularity is already present before packing, contradicting the simple shared prefix-cost relation. At31 trailing ones, direct/left/XOR predictions are each one cell too small.

Next modeling work should derive or learn representation-specific logic simplification, rather than shift the threshold to fit these consumed results. Any replacement still needs fresh prediction-before-label validation and application applicability checks. No model promotion or new accuracy claim.

```sh
.venv/bin/python research/agent/evidence_agent.py \
  'Should we promote the carry-regime model based on its exact training fit?' \
  --candidate reverse_regime
```
