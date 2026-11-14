# Immutable expert routing with abstention

The experimental router sends formulas containing constant-minus-input-dependent subtraction to the original64-row expert, and other arithmetic to the expanded80-row expert. Each selected expert retains its own range-abstention rule. An abstention never triggers a silent switch to the other expert.

| Consumed replay | Estimates / total | Conditional MAE | Unresolved |
|---|---:|---:|---:|
| Original constant-transfer panel | 16/16 | 0.04105 | 0 |
| Original composition panel | 8/16 | 0.31451 | 8 |
| Reserved xxHash application panel | 16/16 | 8.16132 | 0 |

All24 prior selective estimates and eight abstentions reproduce exactly. This preserves the earlier **selective interface**, not the old fallback behavior that returned a number for every case. The xxHash replay retains one cap64 false acceptance; routing does not fix it. All41 application-pool vectors fall within the expanded expert's ranges, but only32 have measured labels and range inclusion is not accuracy or safety evidence.

Seven tests cover nested constant subtraction, operand direction, selected-expert-only execution, no cross-expert fallback, invalid features and nonfinite outputs. `prelut_domain_replay.py` executes the actual routed interface with byte-pinned saved models and checks exact selective preservation. No model fitting or measurement occurred.

This routing rule was designed after examining consumed failures; these results are not fresh validation. Both experts, their bounds and the router must be frozen before another application/composition test. The rule's structural category is intentionally explicit but remains a heuristic; it does not prove that every nested subtraction is covered. Out-of-range cases remain unresolved even if another expert can produce a number. No production promotion.
