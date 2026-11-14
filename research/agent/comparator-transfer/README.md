# Comparator model: changed-composition validation

**Rejected.** The unchanged comparator-trained candidate slightly lowers mean error, but worsens one structural subgroup and introduces a cap64 false rejection.

| Endpoint | Control1937 | Augmented1953 |
|---|---:|---:|
| Packed-cell MAE | 3.62458 | 3.53125 |
| Worst underprediction | 12.60667 | 13.76333 |
| Worst overprediction | 1.42667 | 0.91667 |
| Cap64 false acceptances | 1 | 1 |
| Cap64 false rejections | 0 | 1 |

| Four-circuit subgroup | Control MAE | Candidate MAE |
|---|---:|---:|
| OR, inner threshold5 | 2.25000 | 1.04667 |
| XOR, inner threshold7 | 1.28417 | 0.93417 |
| OR, transformed data input | 10.17000 | 11.80750 |
| AND, XOR-transformed comparison input | 0.79417 | 0.33667 |

The failed third group is `or(addi(in0,7),sltiu(sltiu(addi(in1,k),3),1))`. Cap32/128 errors remain zero. All16 circuits passed5,696 RTL comparisons; archive/netlist/log checks and recomputed metrics are in `audit.json`.

The training data and fixed300-tree,217-feature models are unchanged from [the initial coverage experiment](../comparator-coverage/README.md). Two deterministic refits exactly replay all eight recorded consumed panels. Plan committed atb00b86e2; predictions committed at1a56e23a before any new validation labels. Selection used SHA256 ordering over prescribed new constants; no gain-based selection or tuning. Compute: two fits,16 new synthesis/pack jobs, one worker, no new training measurements.

These are synthetic changed compositions, not an independent application benchmark or full-processor feasibility result. The first experiment's66.38% MAE improvement applies to its related-template panel; this follow-up prevents treating it as a general improvement. Keep both outcomes. No candidate promotion and no post-hoc margin adjustment.

Next: distinguish structural applicability from pooled error, investigate transformed-input coverage and cap-boundary overprediction, and require another prediction-before-label test for any revised model or router.
