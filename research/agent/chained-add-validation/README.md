# Fresh targeted-addition validation

**The frozen addition expert passes every prespecified endpoint on this 16-circuit panel.** Mean absolute error falls 84.94%, and the two cap64 false acceptances disappear. This is synthetic parameter/composition transfer, not a new application or a production safety guarantee.

![Fresh validation comparison](comparison.svg)

| Metric | Original routed experts | Targeted addition expert |
|---|---:|---:|
| Predicted circuits | 16/16 | 16/16 |
| Abstentions | 0 | 0 |
| MAE, packed ICESTORM_LC cells | 9.747714 | 1.467632 |
| Worst underprediction | 32.941378 | 4.195240 |
| Worst overprediction | 12.664683 | 3.726379 |
| Cap64 false acceptances | 2 | 0 |
| Other five budget-error counts | 0 each | 0 each |

All four templates improve in MAE and both directional tails; every template-level budget-error count is no worse. No cases were dropped, and both arms use the same 16-case denominator.

## Protocol

These circuits were reserved in the preceding training plan before its labels were measured. They use four different constants and unshifted/shift5/shift13/shift21 addition patterns; training used unshifted/shift3/shift9/shift17 patterns. The addition expert was fitted on 96 training rows, including 16 new chained additions. The earlier scope restriction was designed using consumed results; **this panel was measured afterward with that restriction frozen**.

Validation plan committed at `f3247772`; model bytes, features, predictions and abstentions at `4ac6d01f` before labels. Zero validation fits, 16 partial-synthesis extractions, 16 full synthesis/pack measurements, one worker and 5,696 sampled RTL comparisons. Eleven targeted router/interface tests pass.

`chained_add_validation.py audit` verifies hashes, packed-cell counts against logs and netlists, feature/measurement RTL identity, feature reconstruction, and exact replay of both original and targeted responses. `audit.json` retains pooled and subgroup metrics and the empty regression list. `targeted-freeze.json` contains the candidate predictions; the legacy numerical `control` in `packed-freeze.json` only supports the measurement harness and is **not the routed reference in this comparison**.

## Scope and next evidence

All 16 formulas deliberately lie in the targeted syntax domain. Outside-domain preservation follows from the unchanged routing path, not this panel. The related synthetic samples do not provide an independent application benchmark or statistical feasibility calibration. Zero observed budget mistakes on 16 cases does not establish zero deployment risk. Retain the current production model until broader independent application and boundary stress evaluation support a release decision.

Reproduce the figure with `.venv/bin/python research/agent/plot_chained_add_validation.py`. The experiment runner refuses to overwrite frozen results; inspect or replay the audit in a separate output location when repeating it. Source hashes and raw synthesis evidence are included.
