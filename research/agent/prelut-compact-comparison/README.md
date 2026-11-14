# Broader graph-descriptor ablation

**Neither augmented arm passes.** This64-circuit consumed development comparison retains eight cell-count features, adds12 interpretable connectivity/constant descriptors for the compact arm, and retains the failed1,024-bin graph augmentation as a third arm.

| Grouped holdout | Counts MAE | Compact MAE | Full graph MAE |
|---|---:|---:|---:|
| Constant groups | 0.33887 | 0.52905 | 0.87842 |
| Whole circuit form | 0.90808 | 1.06128 | 1.45142 |

Compact descriptors reduce structure-held-out cap64 false acceptances7→4 and worst underprediction1.8125→1.59375, but worsen XOR subgroup MAE1.10156→2.11230 and worst overprediction2.28125→6.03125. Under constant holdout they worsen all subgroup MAEs, both tails, cap32 false rejections2→3 and cap64 false rejections0→2. Full graph features also fail; complete endpoints and predictions are retained.

The64 rows comprise16 original coverage-training cases and three16-case consumed panels. Constants are canonical unsigned32-bit values grouped by a fixed SHA256 modulo4; circuit forms are held out whole in the second evaluation. No constants cross train/test within constant folds, and no forms cross within structure folds. No hyperparameter search:24 fixed64-tree ExtraTrees fits,one worker,zero new target labels. Plan and corpus committed at8192d859 before fitting. Features and this study were designed using consumed evidence, so these are development comparisons, not independent validation or production eligibility.

Corpus construction used48 bounded partial-synthesis runs in19.82seconds and reused16 archived netlists. Eight tests pass. An audit reconstructed all64 compact vectors from archived netlists, verified source hashes and every fold's group separation, and recomputed pooled MAE. `audit.json` retains every endpoint regression against counts.

The simple representation remains the stronger development baseline. Next assess a different predictor or a physically motivated residual on those features; do not assume more features improve the model. The seven structure-transfer false acceptances also rule out promoting the count-only model on this evidence.
