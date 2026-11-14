# Existing shift expert: swapped and shared inputs

The unchanged expert improves all four fresh operand-sharing groups, with no observed budget-count regression.

| Fresh group | Control MAE | Scoped expert MAE |
|---|---:|---:|
| Swapped-input logical right shift | 9.8375 | 4.8442 |
| Swapped-input arithmetic right shift | 2.8642 | 0.8763 |
| Shared-input logical left shift | 7.3421 | 6.0287 |
| Shared-input arithmetic right shift | 5.6404 | 5.2075 |
| All16 circuits | 6.4210 | 4.2392 |

Worst underprediction falls18.3533→15.9933; worst overprediction1.8667→1.2733. All cap32/64/128 false-accept/reject counts are zero. All16 satisfy the expert predicate, so routing equals the coverage forest on this panel; it is not a separate learned gain. This panel extends observed behavior to swapped/shared inputs previously admitted but untested by the rule. It does not exhaust all such circuits or certify hardware feasibility.

The expert now passes two fresh related synthetic panels under unchanged parameters. No production promotion: independent new-application validation remains, and the prior mixed panel's three preserved cap64 false acceptances are unresolved. The measured target remains isolated packed cells, not routed CPU area, timing or speedup.

Plan commit `41731876`; frozen paired predictions commit `b8d4abe1` before labels. Two fixed fits, one worker,16 target synthesis/packing jobs plus feature extraction;5,696 sampled RTL comparisons pass. The expert code hash and routed outputs are verified, and the complete consumed replay matches the preceding experiment exactly. [Archive-backed audit](audit.json) verifies metrics, packed counts and source hashes. Known direct-shift/addi-count modulo32 equivalents are excluded; other semantic duplicates are not exhaustively ruled out.

Reproduce `shift_input_validation.py prepare`, `freeze`, `test` in a clean checkout without completed outputs, preserving prediction-before-label order. The next evaluation should freeze this same expert on a new application source without selecting examples using predicted improvement.
