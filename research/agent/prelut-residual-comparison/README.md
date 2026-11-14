# Positive linear model plus residual forest

**Accuracy gain retained; candidate not promoted.** Eight fixed64-tree residual forests learn training-only errors of the saved nonnegative linear models. The same training-range fallback is evaluated without changing the strict budget threshold.

| Development holdout | Count forest MAE | Routed positive MAE | Routed residual MAE |
|---|---:|---:|---:|
| Constant groups | 0.33887 | 0.48119 | 0.21297 |
| Whole circuit form | 0.90808 | 0.85359 | 0.87162 |

Constant-held-out routed residual MAE improves37.15% against the forest; every subgroup improves, underprediction decreases and worst overprediction is unchanged. However, cap64 false rejections increase0→4. All four measured targets are64 cells, predicted64.0004087–64.0038859. These still count as failures under the prespecified strict rule. Do not silently introduce tolerance or rounding after inspecting results.

Structure-held-out routed residual improves the forest's average/direct/left-shift errors and reduces cap64 false acceptances7→3. It is slightly worse than the routed positive model on average and those two subgroups; the stronger-reference regression remains. The unrestricted residual arm also introduces a cap32 false acceptance on this split.

Plan committed at571054c3 before fitting. Eight residual fits,one worker,no new target labels; positive linear models and both references reused unchanged. Residual targets use only each training fold. Forests are stored with hashes; all256 residual/routed predictions reproduce exactly from saved linear coefficients and residual forests. Audit compares both candidates against both references.

This is consumed development evidence, not fresh validation. Next evaluate an explicitly prespecified integer-valued prediction policy and retain any false-acceptance tradeoff; do not count a post-hoc rounding replay as independent success. The structure-transfer regression also remains a separate issue.
