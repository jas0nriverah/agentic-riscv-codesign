# Symmetric integer-rounding audit

**Rounding does not resolve the model tradeoffs.** This post-hoc replay applies the same nearest-integer, ties-to-even policy to every saved model. No fitting, new measurements, epsilon tuning or independent validation occurred; original predictions remain unchanged.

| Rounded development holdout | Forest MAE | Routed positive MAE | Routed residual MAE |
|---|---:|---:|---:|
| Constant groups | 0.328125 | 0.406250 | 0.187500 |
| Whole circuit form | 0.921875 | 0.781250 | 1.000000 |

On constant holdout, rounding removes the residual model's four near64 false rejections. Rounded routed residual passes all endpoints against the rounded forest, but remains worse than the rounded positive model in worst underprediction and cap32 false acceptances.

On structure holdout, rounding the routed residual changes cap32 false acceptances0→3 and cap64 false acceptances3→7, while reducing cap32 false rejections5→2. Its rounded MAE and direct/left-shift subgroup errors are worse than both rounded references. The rounded forest itself also gains three cap32 false acceptances. Quantizing predicted area is not a hardware-feasibility guarantee.

`budget-transitions.json` retains each per-arm decision change with formula, raw/rounded prediction and measurement. Three tests cover exact tie behavior, invalid inputs and a case where rounding removes a false rejection while creating a false acceptance.

No promotion. Future work must separate the area-estimation objective from budget decisions, retain raw predictions, and evaluate any abstention or uncertainty policy with explicit measurement cost. Do not adjust thresholds on these consumed outcomes and report fresh success.
