# Four-measurement workflow comparison

Adding a margin to boundary-priority measurement removes the remaining observed false acceptance, but leaves28 additional circuit–cap pairs unresolved. Prioritizing unresolved cases instead resolves more cases while leaving five false rejections. Neither tradeoff is free.

| Workflow | Simulated measurements | Automatic accept | Automatic reject | Unresolved | False accept | False reject |
|---|---:|---:|---:|---:|---:|---:|
| Point prediction + nearest boundary | 224 | 373 | 123 | 96 | 1 | 0 |
| Acceptance margin + nearest boundary | 224 | 345 | 123 | 124 | 0 | 0 |
| Acceptance margin + unresolved first | 224 | 376 | 157 | 59 | 0 | 5 |

Each of seven panels is evaluated independently at eight requested caps with a four-measurement budget. The totals are816 circuit–cap pairs, not816 independent circuits or224 actual synthesis runs. Selected cases use their previously measured label; actual acquisition failures and runtime are not modeled. Simulations do not cache measurements across cap scenarios.

The margin is the maximum supported positive residual from other panels, as in the preceding audit. Boundary priority sorts absolute distance from the point prediction to the requested cap; unsupported cases sort last. Unresolved-first puts all deferred cases first, then uses the same distance and stable row-order tie break. Selection never receives labels. Unselected unknown cases remain unresolved, and a measured case is reported separately from automatic accept/reject counts.

These fixed policies were compared without tuning, but all data and caps are consumed. **Zero observed errors is not independent validation or a calibrated-risk guarantee.** Models and regression accuracy are unchanged. Four tests cover selection priority, hard budgets, unresolved accounting and label-independent ranking.

The result separates two objectives the agent must not conflate: maximizing resolved decisions and minimizing automatic budget errors. The margin/boundary workflow is a candidate for prospective evaluation only if its extra measurement demand is acceptable. The unresolved-first policy cannot be called a strict improvement because false rejections worsen. Reserved validation circuits remain untouched; no model promotion or new compute-heavy work occurred.
