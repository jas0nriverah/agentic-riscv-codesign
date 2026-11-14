# Training-only expert cross-validation

Generated one held-out prediction from each expert for all128 training circuits. Among48 addition-domain rows, expanded coverage has lower absolute error on24. These are routing-training examples, not independent evaluation or evidence that a gate will improve deployment accuracy.

Formula hashes assign three folds. Each fold fits a fresh scaled positive Ridge on original-cohort non-held-out rows, then two64-tree residual forests: original-cohort versus all non-held-out rows. The shared linear base therefore never sees a held-out row either. Nine fits total, one worker, no new synthesis. Related templates can span folds, so this does not test family-level generalization.

Plan9acc34a1 precedes fitting. The original run completed all fits and saved the models, then stopped because exact equality between batch and scalar replay differed by floating-point rounding. `recover_coverage_crossfit.py` reused those models with zero extra fits; maximum observed difference was1.4211e−14 cells, below the explicit1e−12 absolute tolerance. The original driver remains preserved; replay a completed experiment with the recovery script rather than rerunning training. Output creation refuses overwrites.

Two artifact tests verify fold membership, exclusion from both expert training sets, original-cohort membership, exact128-row identity and numerical replay tolerance. Every split, target, feature vector, prediction and original-fold coordinate-support flag is retained. A future gate must account for fold-specific support and the shift between these reduced-data experts and the final full-data experts; predictions outside fold bounds are not certified support.

Next: fit a small, fixed-complexity gate on this training-only error difference, then compare it on the existing consumed panels. Do not fit gate thresholds or select depth using evaluation labels. Keep all budget endpoints, subgroup errors and abstentions explicit before any fresh validation.
