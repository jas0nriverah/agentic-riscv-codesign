# Fresh carry-boundary validation

**Rejected against both references.** The development-perfect model does not generalize across the hypothesized carry boundary.

| Fresh 16-circuit endpoint | Coverage forest | Prior expert | Regime model |
|---|---:|---:|---:|
| Packed-cell MAE | 1.77396 | 0.50000 | 0.62500 |
| Worst underprediction | 3.70 | 1 | 2 |
| Worst overprediction | 1.77 | 3 | 3 |
| Left-shift MAE | 2.34417 | 0.25 | 0.75 |
| Right-shift MAE | 0.90833 | 1.25 | 1.25 |
| Cap32 false acceptances | 1 | 0 | 1 |
| Cap32 false rejections | 1 | 2 | 1 |

Other cap64/128 error counts are zero for these three arms. Better pooled accuracy against the forest does not override subgroup/tail regressions, or the new false acceptance against the prior expert.

The four prescribed constants have 27,28,29 and31 trailing ones, crossed with four fixed structures. All16 formulas were absent from normalized recorded history. Plan committed at35edeab8; all predictions at0b79cccf before labels. Two deterministic forest refits reproduce consumed panels exactly; neither linear model was refitted. One worker,16 new synthesis/pack measurements and5,696 sampled RTL comparisons. Source hashes, netlist counts, pack logs and all metrics were independently recomputed by `audit_packed_trial.audit`; `contract-audit.json` adds both tail gates for each reference.

The left-shift29 case measures35 cells but predicts33: the proposed regime activates too early and still fails above-cap32 cases elsewhere. At31 trailing ones, direct and XOR cases are underpredicted by one cell. Right-shift measurements at27/28/29/31 trailing ones are34/30/31/31, inconsistent with the shared affine prefix relation. Those cases warrant netlist-level diagnosis rather than another threshold selected from this panel.

These labels are now consumed development evidence. No promotion, application-transfer claim, or hardware safety certification. Preserve this failed experiment when proposing a replacement; require new measurements after any model change.
