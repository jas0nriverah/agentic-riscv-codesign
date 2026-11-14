# Fresh same-family interpolation validation

The frozen exact specialist predicts all16 new measured packed-cell totals exactly. It removes two cap64 false acceptances made by the frozen112-row residual reference.

| Endpoint | Current reference | Exact specialist |
|---|---:|---:|
| Predicted / abstained |16 /0 |16 /0 |
| MAE, packed ICESTORM_LC |5.13879 |0 |
| Worst underprediction |12.56190 |0 |
| Worst overprediction |1.31992 |0 |
| Cap64 false acceptances |2 |0 |
| Worse error counts over integer caps1..2048 |— |None |

The cohort uses the same two constants (−2^31,−2^30) at previously unmeasured shifts3,5,6,8,9,12,18,27. All are inside the measured training shift range. Formula-history exclusion was checked before feature extraction. Plana122b568 precedes the run, and both current-reference and specialist predictions were committed in919ebade before full synthesis labels. No fitting, coefficient changes, rounding or sample replacement followed label collection.

All16 circuits passed5,696 RTL comparisons. An independent archive audit recounts packed cells, checks synthesis logs and RTL/feature identity; the specialist audit replays frozen predictions and checks every shift-pair subgroup plus the full integer-cap range. Two artifact tests verify training exclusion, interpolation scope, exact prediction/label equality and successful audits.

**Scope:** fresh, narrow synthetic interpolation within the measured constant family. This does not validate low-shift extrapolation, unseen constants, new application sources, a different synthesis/toolchain target, CPU speedup or universal hardware accuracy. The reference is the current112-row model, not the unpromoted128-row challenger. Old reserved validation circuits remain untouched. These16 circuits are now consumed evaluation evidence and must not be silently reused as fresh validation or training.

The auxiliary legacy-router files are measurement provenance only. `exact-predictions.json` and `exact-audit.json` are authoritative for the comparison above. No automatic production promotion. A complete inference integration and wider applicability assessment remain separate work.
