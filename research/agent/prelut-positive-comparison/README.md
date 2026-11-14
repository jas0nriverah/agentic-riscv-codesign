# Nonnegative linear model with training-range fallback

**Useful structural-transfer gain, but reject global replacement.** Nonnegative Ridge coefficients avoid the negative-XOR extrapolation failure. A fixed secondary rule uses the count forest whenever any feature lies outside its fold's training range.

| Development holdout | Count forest MAE | Positive Ridge MAE | Range-routed MAE |
|---|---:|---:|---:|
| Constant groups | 0.33887 | 0.48473 | 0.48119 |
| Whole circuit form | 0.90808 | 0.98905 | 0.85359 |

The routed model passes every recorded endpoint against the forest on the structure split: MAE improves6.00%, cap64 false acceptances7→3, direct/left-shift subgroups improve, XOR/right-shift subgroups and both tails are unchanged. The rule falls back on32 of64 cases. Five cap32 false rejections and three cap64 false acceptances remain; passing a relative development gate does not establish safety.

Constant holdout rejects the same candidate: MAE worsens, direct/right-shift subgroups and worst overprediction regress, and cap32 false rejections rise2→6, despite removing one false acceptance. Only5 of64 cases use fallback. Being inside coordinate-wise training ranges does not establish learned accuracy or joint-distribution support.

The unconstrained linear failure remains archived separately. Eight fixed fits,one worker,no new labels. Alpha1,positive coefficients,training-fold scaling and fallback rule were committed atf79515e5 before fitting; no parameter search or threshold tuning. Both models use unchanged grouped splits and count-forest references. All64 circuits remain consumed development evidence.

`audit.json` verifies source hashes, all256 positive/routed predictions from saved coefficients and scalers, training-only bounds, routing decisions and reported metrics. The32/5 fallback counts are reproducible from saved models. No production promotion or independent accuracy claim.

Next diagnose within-range constant errors and compare a constrained residual formulation against this routed baseline on development folds. A chosen revision still requires fresh circuits, unchanged hardware-budget checks and application applicability evidence.
