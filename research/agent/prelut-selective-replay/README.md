# Explicit abstention instead of unsafe fallback

The experimental `prelut_selective_inference.infer` interface returns `requires_measurement` with null prediction and null budget verdict when any count feature is outside its observed training range. It never invokes either learned predictor for these cases. Inside-range output is explicitly `estimate_only`, not certified feasibility. No production code was changed.

| Consumed panel | Estimates | Abstentions | Unresolved after at most4 measurements |
|---|---:|---:|---:|
| Fresh constant panel | 16/16 | 0 | 0 |
| Composition panel | 8/16 | 8 | 4 |
| xxHash sample | 0/16 | 16 | 12 |
| Complete xxHash pool | 0/41 | 41 | 37 |

No xxHash predictive MAE or conditional error rate exists under this policy: it predicts nothing there. These fields are null, not zero. The supported constant/composition subsets have conditional MAE0.04105/0.31451, but the latter excludes eight unresolved circuits and cannot be compared directly with all-case MAE.

Four-measurement reveals use archived labels selected by deterministic formula hash among abstentions. They are post-hoc workflow simulations, not new measurements or validated acquisition gains. Estimated cases remain unverified; `estimated_or_measured_count` is not a certified-success count. No unresolved circuit receives a feasibility verdict merely because the measurement allowance is exhausted.

Four tests cover no-predictor execution during abstention, null verdicts, boundary inclusion, invalid bounds/features/caps and nonfinite model outputs. The replay executes the actual interface against the saved model on all three panels and the complete application pool.

Next expand training beyond reverse-subtraction and evaluate on new application computations. Abstention fixes the misleading interface behavior, not the coverage or accuracy problem. Coordinate ranges alone are not calibrated support and do not certify inside-range estimates.
