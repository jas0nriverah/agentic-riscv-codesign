# Transformed-input comparator coverage refinement

**Not promoted.** Added training coverage sharply improves the new related-template panel but fails subgroup/tail nonregression and introduces a consumed-panel budget mistake.

| Fresh16-circuit endpoint | Prior1953 | Refined1969 |
|---|---:|---:|
| Packed-cell MAE | 8.65313 | 0.38938 |
| Worst underprediction | 13.58333 | 0.96667 |
| Worst overprediction | 0.76333 | 0.88000 |
| Cap64 false acceptances | 0 | 0 |
| Cap64 false rejections | 1 | 1 |

MAE improves95.50%. Three transformed-input groups improve substantially, but the unchanged-input XOR comparator group worsens0.53583→0.60583. Cap32/128 errors remain zero. The small worst-overprediction increase also violates the declared full contract.

Consumed replay retains further regressions, including a new cap64 false rejection on `maximum-validation`. Full metrics and subgroup/tail changes are in `consumed-summary.json`. `contract-gate.json` applies the declared tail endpoints in addition to the generic archive audit's subgroup/aggregate/budget gate. No pooled improvement erases these failures.

The intervention follows the reviewed authored proposal: add16 training circuits covering transformed full-width inputs and nested-comparison thresholds; keep the previous16 comparator training circuits. Baseline1953 and candidate1969 use the same217 features and fixed300-tree forest. Both models receive the same original1937-row population. Exact baseline predictions reproduce all ten consumed panels before measuring the new test set.

Plan/split committed atbad1e2a1 before new labels; predictions committed ata492ab96 before reserved measurements. Two fits, one worker,16 training plus16 validation synthesis/pack jobs;11,392 sampled RTL comparisons pass. Training and validation packed counts were checked against archived netlists and utilization logs. Source, prior-training and proposal hashes are retained.

The held-out16 circuits use related templates with separate constants selected before labels. This is not independent application transfer, proof against every semantic overlap, routed processor feasibility or risk certification. The baseline is the unpromoted comparator model, not the production model. All prior experiments remain intact.

Replay: `comparator_refinement.py prepare`, `train`, `freeze`, `test`, preserving the preregistration/prediction-before-label order in a checkout without completed outputs. Existing artifacts refuse overwrite. Next investigation should isolate gains from transformed-input training without worsening the simpler XOR comparator or older cap-boundary behavior; any revised routing or model needs a new evaluation.
