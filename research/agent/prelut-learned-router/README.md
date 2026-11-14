# Learned expert routing: development result

**Rejected for replacement.** Two small error-difference trees preserve all observed budget decisions and abstentions, but neither improves every accuracy endpoint.

| Consumed panel | Estimates / total | Structural-router MAE | Learned-router MAE | Result |
|---|---:|---:|---:|---|
| Constant transfer (gate training) | 16/16 | 0.041054 | 0.041426 | MAE and subgroup overprediction worsen |
| Composition (gate training) | 8/16 | 0.314509 | 0.258116 | Improves on predicted subset |
| Mixed composition (gate evaluation) | 12/16 | 3.351937 | 3.340969 | Subgroup worst overprediction rises 0.93790 → 1.07904 |
| Reserved xxHash (gate evaluation) | 16/16 | 8.161323 | 8.161323 | Unchanged; cap64 false acceptance remains |

Depth1 and depth2 produce identical selections on these panels. Depth2 was declared primary before fitting; there was no winner selection. Panel denominators differ and their MAEs should not be ranked against one another. All panels were previously consumed; evaluation is held out from **gate fitting**, not independent research validation.

## Method

Frozen specialist + expanded predictor → observed absolute-error difference → two bounded regression trees → budget-preserving expert choice.

The gate fits on 24 rows supported by both experts, from two panels excluded from both experts' fitting data. It uses the eight partial-synthesis cell counts. A positive estimated error difference chooses the specialist; a negative value chooses the expanded expert. Both trees use a minimum leaf size of four; maximum depths are one and two.

The structural router remains the reference. The gate preserves its abstentions and switches only when both experts are in range and agree on every 32/64/128-cell decision plus the caller's cap. Thus their false-acceptance and false-rejection **decisions are unchanged by construction**, including existing mistakes. This is not evidence that the decisions are correct or that support is calibrated. Both error tails and each synthetic template are checked separately.

This design is inspired by error-sensitive allocation in [Mozannar and Sontag, ICML 2020](https://proceedings.mlr.press/v119/mozannar20b.html). Their work studies learning to defer with a cost-sensitive surrogate. This small regression-tree adaptation does not reproduce that method or inherit its theoretical guarantees.

## Diagnosis and next decision

The 24 gate-training rows contain only 17 distinct count vectors. No identical vector has conflicting expert-preference signs, so an exact feature collision does not explain this failure. Both learned rules split only on NOT-cell count; their coarse leaves pool cases whose desired corrections differ. The archived trees and targets make that diagnosis inspectable. A stronger routing experiment needs group-wise validation of richer structure or uncertainty-aware switching, rather than simply promoting a lower pooled MAE.

Do not spend fresh synthesis on either failed candidate as a promotion candidate. Retain the structural router and its known limitations while revising the gate. Any later revised candidate must be frozen before fresh measurements.

## Evidence and compute

- Plan and implementation frozen at `63b87931` before fitting.
- Two tree fits; one worker; zero new labels; about 0.66 seconds for fitting, replay and scoring after loading inputs.
- Saved model hashes, exact training identities/targets, per-panel predictions, subgroup/tail/budget metrics and regressions in `outcome.json`.
- Both saved models replay exactly; every panel preserves predicted indices and all six budget error counts.
- 13 targeted tests pass, including cap-boundary switches, abstention preservation and denominator handling.
- `feature-collision-diagnostic.json` is post-hoc training diagnosis, not validation.

Frozen result files are never overwritten. Production weights remain unchanged.
