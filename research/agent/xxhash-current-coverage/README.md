# Complete saved xxHash pool: current-model inference

The current routed predictor emits estimates for all41 saved extracted computations. That is coordinate-support coverage, not41 verified accurate predictions. The paired datasets contain16 training cases,16 consumed evaluation cases and9 cases with no label in those two datasets.

| Root operation | Pool size | Estimates |
|---|---:|---:|
| add |20 |20 |
| addi |9 |9 |
| mul |6 |6 |
| or |3 |3 |
| xor |3 |3 |

Training and evaluation errors are kept separate. The consumed16-case evaluation reproduces MAE2.23613 packed cells and zero errors at caps32/64/128. Its largest absolute errors are multiplier computations:

| Formula | Measured cells | Predicted cells |
|---|---:|---:|
| `mul(in0,addi(in1,-1417))` |1329 |1344.1207 |
| `mul(xor(srli(in0,15),in0),in1)` |1333 |1318.8039 |
| `xor(srli(in0,13),in0)` |21 |18.9520 |

The two multiplier errors total29.3168 cells of absolute error, about81.9% of this16-case panel's total absolute error. Their approximately1% relative errors should not be confused with the larger relative error of the small XOR case. Standard caps below these multiplier areas do not probe their boundary-decision risk; relevant larger caps need explicit evaluation.

All archived RTL and raw features were verified before inference. Two tests check full-pool identity/roles and exact replay of the prior evaluation metrics. No extraction, fitting or synthesis was added. Nine missing paired labels are not asserted globally unmeasured: they may have older evidence elsewhere and require history lookup before a fresh-label claim.

This static RV32IM/O2 extraction does not measure runtime frequency or whole-application performance. The exact power-constant specialist covers none of these41 formulas. Next useful accuracy work should investigate multiplier residuals and the nine unmatched labels, while preserving the small-circuit relative-error and budget endpoints.
