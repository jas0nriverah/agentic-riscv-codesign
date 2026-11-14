# Semantic LUT feature ablation

**Rejected as a replacement.** Semantic counts improve the large-shift subgroups, but smaller-shift and error-tail regressions remain. All comparisons use consumed data; no fresh-validation claim.

| Panel | Prior routed MAE | Semantic-feature MAE | Gate |
|---|---:|---:|---|
| Constant transfer | 0.041054 | 0.041054 | Unchanged |
| Composition | 0.314509 | 0.314509 | Unchanged |
| Mixed composition | 1.059142 | 0.983414 | Pass |
| Reserved xxHash | 2.684260 | 2.581260 | Add-group worst overprediction worsens |
| Synthetic addition | 1.467632 | 1.397424 | Several subgroup regressions |
| LZ4 | 0.776057 | 0.683803 | Pass |
| Extreme boundary | 4.958604 | 4.085941 | Worst underprediction and two subgroups worsen |

Predicted-case coverage and all six budget-error counts are unchanged on each panel. The boundary panel retains one cap64 false rejection. These conditional metrics use the unchanged per-panel predicted sets; do not rank different panels against each other or aggregate them as independent trials.

## Targeted effect and tradeoff

On the boundary panel, shift30 MAE falls2.847517→0.933413 and shift31 falls2.374989→0.217506. Their worst overpredictions fall10.321489→2.971787 and8.574433→0.584430. The feature hypothesis helps these consumed cases.

However, unshifted boundary MAE rises7.758973→7.879521 and shift1 rises6.852938→7.313324. Pooled worst underprediction rises17.551046→19.604058. The raw linear intercept increases8.497381→9.156860 rather than disappearing. Thus a wire-aware representation is not by itself sufficient for uniform performance.

## Controlled implementation

The same96 training formulas and labels, positive Ridge settings,64-tree residual settings, seeds, syntax routing and coordinate-range abstention are used. Exactly two components are fitted. Raw LUT counts are replaced by nontrivial LUT counts; LUT inversions contribute to NOT counts, constants and wires are omitted. Evaluation labels are excluded from fitting. Outside the addition domain, old experts receive their original raw descriptors, preserving previous behavior exactly.

Plan frozen at `a1582e77` before fitting. Seven panels contain102 consumed evaluation circuits; some original selective panels abstain on cases, with denominators retained in `outcome.json`. All feature vectors are reconstructed from archived netlists, original descriptors and formula/RTL identities are verified, and saved-model outputs replay exactly. Zero new labels or synthesis jobs. Eighteen focused feature/router tests pass.

## Next decision

Keep both raw and semantic alternatives as research artifacts. The next revision should address extreme-constant training coverage and the persistent small-circuit intercept/tail behavior under fixed comparisons, rather than selecting a feature representation using each test label. Any mixture designed from these outcomes is post-hoc and requires new validation. No production promotion or original-model overwrite.
