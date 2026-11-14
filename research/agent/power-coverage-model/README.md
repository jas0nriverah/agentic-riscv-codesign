# Power-constant training expansion: gains with remaining regressions

Adding16 measured training circuits reduces boundary MAE56.3% and synthetic-addition MAE23.2%, while preserving every standard32/64/128 budget-error count. LZ4 error worsens and several subgroup/tail errors remain, so the model is not promoted.

| Consumed panel |112-row reference MAE |128-row residual MAE |
|---|---:|---:|
| Mixed arithmetic | 0.8244 | 0.7883 |
| xxHash | 2.2361 | 2.2341 |
| Synthetic addition | 0.4775 | 0.3665 |
| LZ4 | 0.1313 | 0.3600 |
| Boundary | 1.8614 | 0.8139 |

Units: packed ICESTORM_LC cells. Constants and composition are unchanged. The positive linear base, support bounds, eight semantic features, syntax routing and residual hyperparameters remain fixed. Only the residual forest is refitted on128 rows. This is one64-tree fit on one worker, with no additional synthesis beyond the separately audited training expansion. Plan aa4520d3 precedes fitting.

The training formulas exclude all seven current evaluation panels and the reserved16 validation circuits. Selection of new training coverage was informed by these consumed evaluation failures; these results are therefore development evidence, not an independent gain claim. Standard budget equality does not imply equality at every possible cap.

Two artifact tests verify unchanged parameters/base/bounds, exact training cardinality, evaluation exclusion, support and every subgroup's standard budget counts. Saved training predictions replay exactly. `outcome.json` retains all regressions, including the LZ4 average/underprediction regression, xxHash addition underprediction, synthetic-addition overprediction and boundary high-shift subgroup failures.

This supports further work on coverage more than the prior ad hoc bit-feature expansion, but does not justify a test-specific exception or promotion. Any scoped follow-up must derive its routing from training evidence, preserve negative results and undergo independent validation after the consumed gate is satisfied.
