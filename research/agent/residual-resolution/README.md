# Residual leaf-resolution ablation

**Better pooled accuracy, but not a strict-gate pass.** Changing the residual forest's minimum leaf size2→1 improves every pooled panel where predictions change. The fixed112-row linear model, scaling, feature bounds,64 trees, seed and all other tree parameters are unchanged.

| Consumed panel | Leaf2 MAE | Leaf1 MAE |
|---|---:|---:|
| Constant transfer | 0.041054 | 0.041054 |
| Composition | 0.314509 | 0.314509 |
| Mixed composition | 0.836253 | 0.824365 |
| Reserved xxHash | 2.464503 | 2.236134 |
| Synthetic addition | 0.721765 | 0.477508 |
| LZ4 | 0.828043 | 0.131348 |
| Extreme boundary | 2.233305 | 1.861368 |

Coverage and all six tested32/64/128 budget-error counts remain unchanged. Existing cap64 false rejections remain on the mixed and boundary panels. This says nothing about arbitrary untested budget thresholds.

## Retained tradeoffs

Compared with leaf2, mixed-panel worst underprediction rises1.929285→1.963465 cells. One synthetic-addition subgroup worsens in MAE and both tails. The two-case LZ4 addition subgroup changes from underprediction to small overprediction: worst overprediction rises0→0.055211 cells against all three prior references, even though its MAE drops2.128842→0.038756 against leaf2. No retrospective tolerance or rounding was introduced to erase these failures.

The earlier raw96 and semantic96 references are preserved alongside semantic112/leaf2. The strict gate fails against this complete reference set; the model is not promoted. Near-zero directional-tail failures and substantive errors must both remain visible rather than being hidden in pooled averages.

## Evidence

Protocol frozen at `5addc2e8` before the single fit. Zero new labels or synthesis jobs,one worker. All112 training identities match the prior expansion; the102 consumed evaluation formulas remain outside fitting. Saved model responses replay exactly. Artifact tests verify that leaf size is the only changed model parameter, linear coefficients/scaler/bounds are identical, and stated budget/coverage invariants match the stored results. Thirteen focused tests pass.

This is another consumed development comparison, not independent generalization evidence. The reserved validation panel remains unmeasured. Any subsequent quantization or routing policy must apply a stated rule fairly to all references, retain original continuous results and pass fresh evaluation; it cannot be presented as a fix based on these labels alone.
