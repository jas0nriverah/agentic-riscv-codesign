# Cross-fitted coverage routing: gains, two remaining problem panels

A depth2 routing tree learned from48 training-only held-out addition examples retains the boundary improvement without its earlier subgroup regressions. It still worsens LZ4 and xxHash addition worst-underprediction, so it fails the overall gate.

| Consumed panel | Current MAE | Routed MAE | Expanded selections |
|---|---:|---:|---:|
| xxHash | 2.2361 | 2.2341 | 4 |
| Synthetic addition | 0.4775 | 0.4621 | 4 |
| LZ4 | 0.1313 | 0.3600 | 2 |
| Boundary | 1.8614 | 0.8107 | 8 |

Other three panels are exactly preserved. Units: packed ICESTORM_LC cells. All subgroup32/64/128 budget counts remain unchanged. Boundary and synthetic-addition comparisons have no declared subgroup/tail regressions; this does not override failures elsewhere.

The gate predicts original-minus-expanded absolute error from eight semantic features. Its target comes from training-only three-fold expert predictions, including a freshly fitted linear base within each fold. Select expanded for strictly positive predicted gain; ties and unsupported cases retain original. Maximum depth2, minimum leaf8 and seed2026111504 were frozen inbfebce7b before fitting. One gate fit, no search, new synthesis or evaluation-label fitting.

Two artifact tests verify48-row gate-training membership, fixed complexity, exact expert response selection and every standard budget count. Saved gate predictions replay exactly. `outcome.json` includes the tree, decisions, predicted gains and all failures. Fold experts use fewer examples than final experts, and circuit templates overlap across folds; this is a development router, not calibrated expert selection or independent validation.

The current model remains unchanged. Fresh validation is still deferred until the remaining consumed regressions are addressed without test-specific exceptions or budget degradation.
