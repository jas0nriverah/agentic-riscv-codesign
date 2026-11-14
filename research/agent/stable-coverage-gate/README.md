# Fold-consistency filter: no supported switches

All three routing leaves fail the fixed training-fold consistency rule. Consequently the filter makes **zero switches** and reproduces the current model exactly on all102 evaluation circuits. Its passing nonregression flag is a no-op result, not an accuracy improvement.

| Leaf | Fold0 mean gain | Fold1 mean gain | Fold2 mean gain | Allowed |
|---|---:|---:|---:|---|
|1: low constant popcount |9.0284 |8.2220 |−0.9326 |No |
|3 |−0.6731 |−0.0352 |−0.0565 |No |
|4 |−0.2085 |1.2854 |0.3138 |No |

Gain is original absolute error minus expanded absolute error in packed cells. Every leaf has at least two eligible observations per fold, but each has a negative fold mean. The apparent average benefit is not consistent across these partitions. Small, related training cohorts limit interpretation; these fold means are not independent confidence intervals.

Plan23e9d586 fixes the rule before replay: permit only leaves with at least two training cross-fit rows from each fold and strictly positive mean gain in every fold. No threshold adjustment, new fitting, evaluation-label use or synthesis. The tree itself was trained using all cross-fit targets, so this sign check is a development heuristic rather than independent calibration.

Two tests verify positivity/count/fold requirements and exact no-op response identity. Every leaf statistic and panel response is retained. No promotion. This result argues for stronger training coverage or grouped routing validation; weakening the filter merely because it suppresses desired test improvements would turn it into test-driven tuning.
