# Structural support for packed-area errors

The audit examines the exact 1,937 fitting formulas. It replaces integer literals with `#`, preserves operation order and input identity, and counts matching whole-expression shapes. Subtree Jaccard retrieval provides three inspectable training neighbors for each consumed evaluation group. This is a structural diagnostic, not semantic equivalence or a calibrated out-of-distribution score.

| Consumed group | Selected-model MAE (packed cells) | Matching training shapes |
|---|---:|---:|
| QOI shifted-add/subtract | 27.573 | 0 |
| Structural shifted-subtract/add | 23.844 | 0 |
| Latest shifted-subtract/add | 25.992 | 0 |
| Latest subtract/arithmetic-shift | 5.083 | 0 |
| Earlier OR/comparison composition | 7.204 | 4 |

Nearest structural neighbors explain a coverage gap, not model causality: the shifted-subtract/add query retrieves `slli(sub(in0,in1),16)` (33 packed cells), which omits the outer addition. The QOI query retrieves an arithmetic-shift truncation composition (18 cells). Actual forest behavior cannot be inferred from these neighbors.

**Next controlled experiment:** add 16 newly measured training formulas across shifted add/sub compositions and subtract/arithmetic-shift. Keep the selected 217 features, fixed 300-tree estimator and existing 1,937 training rows. Compare against the unchanged control. Freeze both predictions before measuring 16 new related evaluation formulas. Also replay consumed panels descriptively; do not use them as independent validation. Report subgroup MAE, worst under/overprediction and cap32/64/128 false acceptances and rejections. Reject promotion if a budget-error count or subgroup MAE worsens; retain all outcomes. Any success on related templates still requires a new application-level evaluation.

Bound: two model fits, one worker, 32 total circuit measurements/packing jobs, no paid compute or hyperparameter sweep. Choose exact-new training and evaluation formulas, verify disjointness against recorded experiment history, and preserve the selection before measurement. Constants affect hardware mapping; the four matching comparison examples demonstrate that ignoring literals is insufficient for declaring coverage adequate.

[Complete audit](packed-coverage-audit.json) includes all groups, labels, predictions, support counts and retrieved neighbors. Run `.venv/bin/python research/agent/packed_coverage_audit.py` in a clean checkout without its output file to reproduce; completed output is protected against overwrite. No fitting or native synthesis is performed by the audit.
