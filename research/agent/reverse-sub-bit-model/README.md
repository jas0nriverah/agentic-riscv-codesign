# Exploratory carry-prefix area expert

A five-coefficient linear model fitted to15 eligible training circuits exactly explains their measured costs and predicts15 consumed validation circuits exactly. It is a promising feature hypothesis, **not independent validation**.

| Learned term | Coefficient |
|---|---:|
| Direct constant-minus-input | 65 |
| Constant-minus-left-shift1 | 64 |
| Reverse subtraction XOR input | 66 |
| Constant-minus-right-shift3 | 61 |
| Constant trailing one-bits | −1 |

The input is one-hot structure plus trailing ones in the32-bit constant. All-ones constants are outside this expert; other operations and shift amounts fall back unchanged. Predictions are rounded to nonnegative integer packed cells. Only the existing training split is fitted; the feature hypothesis and scope were chosen after inspecting consumed validation failures, so replay is explicitly post-hoc.

| Consumed16-circuit replay | Coverage forest | Bit-feature expert with fallback |
|---|---:|---:|
| MAE | 1.24104 | 0.02917 |
| Worst underprediction | 4.77333 | 0 |
| Worst overprediction | 0.80333 | 0.46667 |
| Cap64 false acceptances | 2 | 0 |

The only residual error is the excluded all-ones case. Coefficients, training/implementation hashes and replay predictions are retained. The fit uses least squares with rank5; no target synthesis is added. Three tests cover32-bit constant representation, scope, orientation and unchanged fallback.

Z3 proves `C − x = ~x + (C + 1)` modulo2^32 for all inputs. Trailing ones in C become trailing zeros after adding one, motivating a carry-prefix feature. This functional identity does **not** prove the empirical cell-count relation, hardware feasibility, equivalent synthesized cost or its behavior on other targets/toolchains. `algebra.json` retains that narrow result.

Freeze this expert and validate new constants/compositions before any promotion. It has not fixed the global model's unrelated heatshrink regression; using the original baseline outside a future expert is a separate policy requiring evaluation. Do not report the consumed replay as a fresh97% accuracy improvement.
