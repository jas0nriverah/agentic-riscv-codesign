# New power-constant training coverage

Sixteen new training circuits now have verified synthesis labels. The cohort uses constants−2^31 and−2^30 with shifts2,4,7,11,16,20,24,29. Both constants yield the following measured packed-cell totals at each shift:

| Shift | 2 | 4 | 7 | 11 | 16 | 20 | 24 | 29 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Packed ICESTORM_LC | 89 | 83 | 74 | 62 | 47 | 35 | 23 | 8 |

The formula list was checked against normalized formula history and frozen in9fc4804e. Pre-mapping features and legacy reference predictions were committed in446f3e8c before full labels. All16 full measurements passed5,696 RTL comparisons. The audit independently recounts packed cells, compares packing logs, checks RTL/feature identity and replays frozen legacy predictions. One worker,16 partial and16 full synthesis measurements; no model fitting.

These are **training-only labels**, selected after observing failures on consumed development data. They are not independent validation or evidence of improved accuracy. The frozen legacy router responses are provenance checks; they are not the current model comparison. The older reserved16 validation formulas remain untouched. Their declaration still lives in `extreme-add-coverage/plan.json`; this new cohort declares no replacement validation set.

Two artifact tests verify cohort uniqueness, exclusion from previous training/reserved formulas, measurement completion and no promotion. The next fit can add these16 rows to the fixed112-row corpus, preserving a128-row manifest and comparing against the existing model on all consumed subgroup/tail/budget endpoints before any fresh validation.
