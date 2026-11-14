# Measurement allocation from model disagreement

**No policy dominates.** A fixed four-measurement allowance is replayed on each64-circuit consumed development panel. Ranking sees only formula and three model predictions; measured labels are revealed afterward. Models are unchanged.

| Panel / endpoint | Before measurement | Disagreement: remaining | Boundary proximity: remaining |
|---|---:|---:|---:|
| Constant: cap32 false acceptances | 1 | 0 | 1 |
| Constant: cap64 false rejections | 4 | 4 | 0 |
| Structure: cap64 false acceptances | 3 | 3 | 0 |

Other errors remain: two constant-panel and five structure-panel cap32 false rejections. On the constant panel, boundary proximity spends all four measurements on predictions within0.004 cells above64, while disagreement catches the sole false acceptance. On structure holdout, disagreement misses every false acceptance that boundary proximity catches.

Policy: prioritize the number of caps with committee feasibility disagreement, then prediction spread, nearest boundary and deterministic formula hash. The committee is count forest, supported positive and supported residual. This is a heuristic, not calibrated uncertainty. Four tests verify ordering, permutation invariance, label-field rejection and invalid-input handling.

`outcome.json` retains selections, all remaining endpoints and exact uniform-random expected remaining error counts. Replacing selected predictions with their known labels estimates a measurement-assisted workflow, not improved ML accuracy. No new synthesis, retraining or independent acquisition validation occurred. Actual future measurement failures and costs must also be included.

Next prospective evaluation should freeze the selection rule and its intended error priority before labels; account for measurement budget and remaining false acceptances/rejections separately. Do not choose whichever policy won after observing the application labels. The ranking API never receives labels and cannot execute measurements itself.
