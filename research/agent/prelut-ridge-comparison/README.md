# Regularized linear count predictor

**Rejected.** Fixed Ridge(alpha1), with scaling fitted only inside training folds, does not improve the count forest. Clipping negative predictions at zero prevents negative area values but does not make extrapolation safe.

| Development holdout | Forest MAE | Ridge MAE | Rounded Ridge MAE |
|---|---:|---:|---:|
| Constant groups | 0.33887 | 0.53991 | 0.46875 |
| Whole circuit form | 0.90808 | 14.63602 | 14.60938 |

Constant holdout removes the forest's one cap32 false acceptance but increases false rejections2→5 (4 after rounding). Structure holdout introduces17 cap32 false acceptances and increases cap64 false acceptances7→8 (12 after rounding). All predictions and endpoints remain in `outcome.json`.

The held-out XOR fold explains the severe failure: training XOR cell counts span0–1, while test counts span32–33. Ridge learns an unscaled XOR-count coefficient of−2.0374; all16 held-out XOR raw predictions become negative and clip to zero. Whole-form holdout exposes this failure; the constant split alone would not. Nonnegative outputs are not a substitute for support checks or suitable model constraints.

Eight fixed fits,one worker,no new labels,no tuning. Plan committed at32f69f4c before fitting; the stored forest predictions and identical splits are reused as reference. Rounded predictions were prespecified as a secondary arm. `audit_prelut_ridge.py` replays every prediction from saved coefficients/scalers and records per-fold input ranges. Training-range diagnostics are descriptive, not calibrated out-of-distribution guarantees.

All64 examples remain consumed development data. No promotion. Next consider physically constrained coefficients and explicit support handling, with the same held-out-form and hardware-budget tests. Retain this failure instead of silently replacing the unconstrained model.
