# Nested-comparator training coverage

Adding16 measured comparator circuits improves a reserved16-circuit panel, but the global candidate is **not promoted** because four consumed panels worsen.

| Fresh reserved panel | Control1937 | Augmented1953 |
|---|---:|---:|
| Packed-cell MAE | 1.23208 | 0.41417 |
| Worst underprediction | 3.33000 | 0.91000 |
| Worst overprediction | 1.67000 | 0.84333 |
| Cap64 false acceptances | 2 | 0 |
| Cap64 false rejections | 2 | 2 |

MAE falls66.38%; all four subgroup MAEs improve. Cap32/128 error counts remain zero. Counts refer to isolated iCE40 packed logic cells, not full-CPU placement, timing or speedup. These are related synthetic templates, not independent application validation or statistical risk certification.

The intervention addresses nested Boolean comparisons combined with full-width OR/XOR/AND inputs. The original three cap64 failures all measured65 cells while predictions were62.17–63.93; they are outside the shift expert. On that consumed panel, augmentation reduces false acceptances3→2, so it does not resolve the original failure set.

| Consumed panel with MAE regression | Before | After |
|---|---:|---:|
| QOI | 1.74855 | 1.77302 |
| Changed structural compositions | 8.76875 | 9.21292 |
| Maximum validation | 7.98250 | 8.04125 |
| jsmn | 2.21711 | 2.40898 |

All consumed cap error counts are no worse. This does not override accuracy regressions. Complete consumed endpoints remain in `consumed-summary.json` and frozen predictions in `consumed-replay.json`.

Protocol: plan committed at2e7462cc before new labels; predictions frozen at802bf939 before reserved labels. Two300-tree fixed-parameter fits,217 features, one worker,16 training plus16 validation synthesis/pack measurements,11,392 RTL comparisons. No hyperparameter sweep or label-driven sample selection. `audit.json` recomputes fresh metrics and compares archived netlist counts with pack logs. Training archives were cross-checked similarly. Existing experiments remain unchanged.

[Conformal Risk Control](https://arxiv.org/abs/2208.02814) treats risk calibration as a separate procedure with assumptions; a small correlated coverage experiment supplies neither independent calibration nor certification. No post-hoc safety margin is fitted here.

Replay stages: `.venv/bin/python research/agent/comparator_coverage.py {prepare,train,freeze,test}` (one stage per invocation; outputs refuse overwrite). Requires the recorded native toolchain. Next: investigate a structural expert for these comparisons, validate changed compositions before promotion, and retain the present global-regression result.
