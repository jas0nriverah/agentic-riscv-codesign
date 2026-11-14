# Shared-underprediction diagnosis

Audited 154 rows: all112 training circuits plus42 addition-routed evaluation circuits. One identical eight-feature vector has conflicting targets (32 and34 packed cells), both in reverse-subtraction training. Its minimum possible summed absolute error for a deterministic count-only predictor is2 cells. This confirms some information loss, **but does not explain the current addition failures**: no conflicting exact feature collision was found for those evaluation circuits. Equality, range and the absolute-error lower bound were independently recomputed from saved rows.

The remaining cap89 false acceptance after four simulated measurements is in the commuted-addition boundary panel. Two unanimously underestimated examples are:

| Formula | Measured packed cells | Four-model prediction range |
|---|---:|---:|
| `add(addi(in1,-2147483648),in0)` | 95 | 75.396–84.438 |
| `add(addi(in0,-2147483648),slli(in1,1))` | 92 | 72.507–81.450 |

The acquisition rule measures the first example; the second survives. Shared bias, rather than a large committee spread near the requested boundary, is the issue. This audit does not establish its physical cause. The result argues against treating extra correlated votes as independent evidence.

## Literature-informed next experiment

[Conformal Risk Control](https://arxiv.org/abs/2208.02814) controls expected monotone loss using calibration. For our application, increasing an acceptance margin makes the indicator of false acceptance nonincreasing. That is distinct from controlling error conditional on acceptance: the acceptance denominator changes. Coverage and false rejections must remain explicit; refusing every circuit is not a useful improvement.

[Conformal Prediction Under Covariate Shift](https://arxiv.org/abs/1904.06019) requires known or accurately estimated density ratios for its weighted construction. Our hand-built template panels and small application samples do not establish those prerequisites. We therefore cannot attach distribution-free guarantees to an arbitrary residual margin or committee range.

Next bounded implementation: leave one entire consumed panel out of residual-margin selection, freeze a one-sided rule, and report all panel/cap acceptance, rejection and unresolved counts. Use this only as a development stress test: model selection already used these panels. Keep the point prediction unchanged so acquisition gains cannot masquerade as lower regression MAE. Only a separate, predeclared calibration/evaluation sampling process could support a subsequent risk claim. Do not spend the reserved16 validation circuits while selecting the rule.

No new fits, synthesis, model promotion or production changes. `outcome.json` retains source hashes and all conflicting rows; `semantic_collision_audit.py` reconstructs features from the archived training netlists.
