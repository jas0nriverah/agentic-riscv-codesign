# Extreme-constant coverage expansion

**Substantial consumed-panel gains, but the full replacement gate still fails.** Two fixed model fits use112 training rows: original96 plus16 explicitly training-only measurements. The102 consumed evaluation circuits remain excluded from fitting.

| Panel | Raw96 reference MAE | Semantic96 reference MAE | Semantic112 MAE |
|---|---:|---:|---:|
| Constant transfer | 0.041054 | 0.041054 | 0.041054 |
| Composition | 0.314509 | 0.314509 | 0.314509 |
| Mixed composition | 1.059142 | 0.983414 | 0.836253 |
| Reserved xxHash | 2.684260 | 2.581260 | 2.464503 |
| Synthetic addition | 1.467632 | 1.397424 | 0.721765 |
| LZ4 | 0.776057 | 0.683803 | **0.828043** |
| Extreme boundary | 4.958604 | 4.085941 | 2.233305 |

Coverage and all six budget-error counts are unchanged on every panel. The boundary panel still has one cap64 false rejection. The synthetic-addition and mixed-composition panels pass all checked subgroup/tail endpoints against both references.

## Remaining failures

- LZ4 pooled and targeted-subgroup MAE worsen against both references. Worst underprediction improves versus raw96 but worsens versus semantic96.
- Boundary shift30 worst underprediction rises0→0.458458 cells, despite its MAE improving2.847517→0.702769 versus raw96. Overall boundary tails improve: worst underprediction17.551046→12.316786 and worst overprediction10.321489→2.398660.

These failures remain in `outcome.json`; no tolerance was widened afterward. Pooled improvement does not override subgroup failures. The global linear intercept rises again, to10.807411, so an intercept-only diagnosis remains insufficient for the full residual model.

## Controlled comparison

Training coverage is the only change relative to semantic96: fixed positive Ridge and64-tree residual parameters, same semantic features, same syntax routing, no tuning. Raw96 remains a second reference to prevent hiding earlier regressions. Outside the addition domain, original experts still use raw features. Every saved candidate response replays exactly after reloading the model.

Training labels and the fit protocol were committed at `9f242954` before fitting; the training-measurement protocol had already fixed the two-fit recipe before labels. Zero new labels during fitting,zero evaluation measurements,one worker. Eighteen feature/router tests pass. The16 reserved validation circuits remain unmeasured because this consumed gate failed.

This is development evidence, not independent validation or production approval. Next decisions must address the LZ4 average-error tradeoff and remaining subgroup underprediction without label-selected per-case switching. Do not erase earlier global-replacement, semantic-feature or large-shift failures.
