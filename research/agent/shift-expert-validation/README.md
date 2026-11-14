# Scoped direct-input shift expert

Use the shift-coverage model only for a root `sll`/`srl`/`sra` whose data operand is a direct input and whose count is a direct input plus an integer constant. Preserve the original control elsewhere. This is an explicit structural rule selected after earlier failures, not a learned router or a correctness guarantee.

| Fresh16-circuit panel | Original | Global coverage | Scoped expert |
|---|---:|---:|---:|
| MAE, packed cells | 4.5635 | 4.4965 | 4.3802 |
| Worst underprediction | 16.1733 | 16.0000 | 16.0000 |
| Worst overprediction | 1.8667 | 1.3333 | 1.3333 |
| Cap64 false acceptances | 3 | 3 | 3 |
| Other cap32/64/128 error counts | 0 | 0 | 0 |

The expert passes this fresh panel's no-worse-subgroup/error-count gate. Logical-right-shift MAE improves8.9733→8.4992 and arithmetic-right-shift0.9350→0.6758. Added-input shifts and near-cap comparison circuits exactly retain the original predictions, avoiding the global coverage model's regressions. Preservation is mechanical, not a learned gain. **Three false acceptances remain**; passing a nonregression gate does not mean safe automatic feasibility.

On the five earlier non-jsmn panels, no formula meets the applicability rule, so every prediction is unchanged. One consumed jsmn formula changes, reducing its aggregate MAE2.2171→1.0704; that formula is equivalent to new training data and is not independent transfer. The predicate permits both input names, but this fresh panel tests data=`in0`, count=`in1` only; shared-input and swapped-input behavior remain unvalidated.

Plan/rule commit `cae1795d`; paired predictions commit `cd578088` before labels. Two fixed fits (1,937 and1,965 rows), one worker,16 target measurements plus feature extraction, and5,696 sampled RTL comparisons. Known direct-shift count-offset equivalents are excluded during fresh selection. [Audit](audit.json) verifies frozen-source hashes, packed archives, metrics and the routed gate. [Consumed replay](consumed-routing.json) retains eligibility and budget counts. Two tests cover applicability boundaries and exact preservation outside them.

No production promotion. This is a small related synthetic panel, and the expert leaves the original unsafe decisions intact. Next validation needs a new application containing eligible structures, alongside a measurement policy for remaining budget risk. Run `shift_expert_validation.py prepare`, `freeze`, `test` in a clean checkout without completed outputs; freeze predictions before labels.
