# Integer estimates versus hardware-budget decisions

**Do not use rounded area estimates as feasibility certificates.** Uniform nearest-integer, ties-to-even rounding removes the tiny LZ4 overprediction, but creates six new false-acceptance case/budget pairs on other consumed panels. The existing32/64/128 checks miss these transitions.

| Consumed panel | Continuous leaf1 MAE | Rounded leaf1 MAE | New false-acceptance caps after rounding |
|---|---:|---:|---|
| Constant transfer | 0.041054 | 0 | None |
| Composition | 0.314509 | 0.375 | None |
| Mixed composition | 0.824365 | 0.666667 | 84 |
| Reserved xxHash | 2.236134 | 2.187500 | None |
| Synthetic addition | 0.477508 | 0.437500 | 80;89 on two circuits |
| LZ4 | 0.131348 | 0 | None |
| Extreme boundary | 1.861368 | 1.875000 | 81;84 |

For example, a measured90-cell circuit predicted89.1565 cells is rejected at cap89 using the continuous estimate, but incorrectly accepted after rounding to89. This does not require a half-integer tie or numerical epsilon.

## Fair comparison and remaining failures

The same rounding rule is applied to all four saved models. Rounded leaf1 still worsens one synthetic-addition subgroup's MAE against rounded leaf2 and has more false acceptances at cap89. It therefore does not pass the complete model-comparison gate even among rounded references. The continuous results and their failures remain unchanged.

All integer caps1 through2048 are audited through exact per-case error intervals. This is a sensitivity grid, not a probability distribution of deployment budgets. Summed case/cap error pairs must not be reported as independent samples or empirical risk under a real workload distribution. Abstentions remain missing estimates, never zero/correct predictions.

## Evidence

Implementation frozen at `c132416d` before replay. No fits, new labels, synthesis jobs, threshold tuning or production changes. Source hashes, raw/rounded error intervals, pooled/subgroup metrics and compact regressed-cap ranges are retained in `outcome.json`. `new-false-acceptances.json` identifies all six new case/budget pairs. Seven tests pass, including exhaustive agreement of interval formulas with direct decisions across2048 caps on a varied prediction/target grid, exact ties and invalid inputs.

This extends the earlier negative [integer-policy result](../prelut-integer-policy/README.md) to the current models; it does not overwrite it. Keep numerical display/area-error reporting separate from hardware decisions. Future work should evaluate explicit uncertainty or measurement policies against requested caps, retaining cost and unresolved counts, rather than rounding away unfavorable tails.
