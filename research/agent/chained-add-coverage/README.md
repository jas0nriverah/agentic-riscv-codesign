# Targeted chained-addition coverage

**The syntax-scoped revision passes consumed-panel checks and is ready for fresh validation.** It is not promoted. The global expanded-expert replacement failed a worst-overprediction check and remains archived.

| Consumed panel | Estimates | Prior MAE | Targeted MAE | Budget outcome |
|---|---:|---:|---:|---|
| Constant transfer | 16/16 | 0.041054 | 0.041054 | Unchanged |
| Composition | 8/16 | 0.314509 | 0.314509 | Unchanged |
| Mixed composition | 12/16 | 3.351937 | 1.059142 | Existing cap64 false rejection remains |
| Reserved xxHash | 16/16 | 8.161323 | 2.684260 | Cap64 false acceptances 1 → 0 |

Coverage and abstentions are unchanged on all four panels. Every checked synthetic-template or xxHash root-operation subgroup, both error tails, pooled MAE and all six budget error counts are no worse. Mixed-panel worst underprediction drops 14.16250 → 2.93851 and worst overprediction 12.43469 → 1.75376. xxHash worst underprediction drops 32.94138 → 14.19611; worst overprediction is unchanged.

## What changed

Sixteen new training circuits cover `add(input, addi(other_input, constant))`, with optional left shifts 3/9/17 on the first operand and four signed/bit-pattern constants. A positive Ridge model and a 64-tree residual model use the same fixed settings as before, fitted on the original 80 rows plus these 16 measurements. No evaluation-panel rows enter fitting.

Replacing the entire expanded expert reduced MAE but changed unrelated multiplication and rotation predictions, worsening xxHash worst overprediction. After observing that failure, the follow-up `chained_add_router.py` restricts the revision to exact two-independent-input chained-add syntax, optionally left-shifting the first input. All other formulas use the original router. Covered cases retain explicit range abstention; they never silently fall back.

This is a **post-hoc domain restriction on consumed evidence**, not fresh validation. It is narrower than a general additive-operator improvement and is not a calibrated hardware guarantee.

## Evidence and next step

Training protocol frozen at `fea9496a`; features, original model responses and source hashes frozen at `d54ab951` before measurement. Sixteen partial extractions and sixteen full synthesis/pack measurements completed with one worker and 5,696 sampled RTL comparisons. Two model fits; no tuning. Eight focused interface tests pass.

`audit_chained_add_coverage.py` verifies source hashes, feature reconstruction, feature/measurement RTL identity, packed netlist/log counts and exact original response replay. It then reloads the new weights, recomputes targeted predictions and checks all consumed endpoints. Raw global failures remain in `fit-outcome.json`; post-hoc targeted results are in `targeted-replay.json`.

`plan.json` reserves sixteen normalized-new validation circuits with distinct constants and shifts 5/13/21. They remain unmeasured. Freeze the targeted router, model bytes and predictions before measuring those circuits. These will test synthetic parameter/composition transfer, not a new application or CPU speedup. Production models remain unchanged.
