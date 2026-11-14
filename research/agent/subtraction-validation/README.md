# Subtraction-only expert validation

The input-AST router uses the arithmetic-coverage forest only when a formula contains `sub`; all other predictions exactly preserve the original control. This rule was chosen after consumed-panel regressions and then frozen before a fresh 16-circuit test. It is not a learned semantic router.

| Fresh related-composition panel | Control | Global coverage | Routed |
|---|---:|---:|---:|
| MAE, packed cells | 8.9023 | 7.6227 | 7.1910 |
| Worst underprediction | 17.4900 | 10.8600 | 10.8600 |
| Worst overprediction | 22.0667 | 25.2300 | 22.0667 |
| False acceptances, all caps | 0 | 0 | 0 |
| Cap64 false rejections | 3 | 3 | 3 |

**Reject promotion:** the shifted-add-minus-XOR subgroup worsens from 0.6975 to 1.5792 packed-cell MAE. Routed group errors are 15.4617, 5.2858, 1.5792 and 6.4375; the corresponding control errors are 15.4617, 12.1242, 0.6975 and 7.3258. Aggregate gains and unchanged budget counts do not satisfy the no-subgroup-regression gate.

The post-hoc consumed replay repaired earlier subgroup regressions, but fresh constants exposed another one. Presence of subtraction alone is insufficient to characterize the model's useful domain. The first, non-subtraction group is mechanically preserved; that is a routing invariant, not a learned improvement. Remaining cap64 false rejections also persist.

Plan/rule commit `c326fc9a`; prediction freeze `44898167` precedes labels. The same two forests use 1,937/1,953 fitting rows and 217 features; both exactly replay earlier predictions. Compute: two fixed fits, one worker, 16 target syntheses and pack jobs plus synthesis-backed feature extraction. All 5,696 sampled RTL checks pass. Archive-backed audit verifies packed counts/logs, frozen-source hashes and metrics; [audit.json](audit.json) records the subgroup rejection. This panel uses new parameters in related compositions, not independent applications, routed timing or CPU integration.

Replay stages with `subtraction_validation.py prepare`, `freeze`, then `test` in a clean checkout without completed artifacts. Run the read-only audit with `audit_packed_trial.py research/agent/subtraction-validation --candidate routed`. No default model is changed. A next intervention must account for operand composition and shift range, with new validation rather than another claim on this consumed panel.
