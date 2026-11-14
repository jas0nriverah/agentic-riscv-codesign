# Scoped comparator expert: fresh validation

The frozen structural expert passes the fresh subgroup, tail and budget-count gates. It uses the1969-row refinement only for root OR/XOR expressions combining an offset input with a nested unsigned comparison of an offset input; otherwise it preserves the1953-row comparator model.

| Fresh16-circuit endpoint | Prior comparator | Scoped expert |
|---|---:|---:|
| Packed-cell MAE | 9.38625 | 1.00583 |
| Worst underprediction | 14.84667 | 2.26000 |
| Worst overprediction | 0 | 0 |
| Cap32/64/128 false accepts and rejects | 0 | 0 |

MAE improves89.28%. All three eligible groups improve: new full-width data offsets11/19 and swapped inputs. The fourth group falls outside the rule and is preserved exactly. Twelve of16 circuits are eligible. The global refinement achieves slightly lower pooled MAE0.97917 on this panel; routing deliberately retains the control outside the tested structural scope and is not inherently a better regressor.

The rule was selected after consumed-panel failures. Its saved-prediction replay removes additional regressions relative to the1953-row comparator across11 consumed panels, mostly by selecting no examples in older panels. That preservation is mechanical. The reference itself is unpromoted and has pre-existing budget errors; this experiment does not establish superiority to production or safe general feasibility.

Rule/plan committed atee70ca53; predictions committed at20cba6d2 before labels. Two unchanged fixed300-tree fits,217 features, one worker,16 new synthesis/pack measurements,5,696 sampled RTL comparisons. All ten prior consumed prediction panels replay exactly. The current expert hash and routed outputs match the frozen copies. `audit.json` verifies packed archives and metrics; `contract-gate.json` additionally checks both error tails.

This is one small related synthetic panel, not independent application validation. Known direct-shift normalization is not a general semantic-independence proof. No model promotion. Next: measure applicability on new application computations and validate a broader set of control/sharing structures, retaining near-budget cases and original-reference comparisons.

Replay `comparator_expert_validation.py prepare`, `freeze`, `test` without overwriting existing evidence. The plan distinguishes inherited training-history metadata from its new selection. All historical experiments and negative results remain retained.
