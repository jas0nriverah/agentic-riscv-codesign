# Mapping versus packing error diagnosis

The two largest addition-boundary underpredictions are not explained by an unusually large increase in cell count during packing. Their packed totals exceed mapped LUT counts by just two cells, like many well-predicted cases.

| Boundary case | Predicted cells | Measured packed cells | Mapped LUT4 | Mapped carry | Packed carry-enabled cells |
|---|---:|---:|---:|---:|---:|
| Unshifted INT_MIN addition | 84.438 | 95 | 93 | 30 | 30 |
| Shift1 INT_MIN addition | 81.450 | 92 | 90 | 29 | 29 |
| Unshifted−1 addition | 97.081 | 95 | 93 | 30 | 30 |

Across38 saved circuits (16 synthetic addition,6 LZ4,16 boundary), packed-minus-mapped-LUT totals are2 for28 cases and3 for10. Every packed total was independently recounted from archived ICESTORM_LC cells and matched its recorded synthesis label. Both largest errors exceed10 cells, much larger than these observed packing increments. The unshifted INT_MIN and−1 circuits have identical mapped resource counts but substantially different model predictions.

This narrows the hypothesis: the predictor's pre-mapping representation/model is failing to anticipate mapped logic resources in these cases. It does **not** prove a causal mechanism or a universal LUT-plus-two rule. Carry-enabled cells can also contain LUT logic, so LUT and carry totals must not simply be added. All audited targets are combinational (zero packed DFF-enabled cells).

The mapped and packed statistics require synthesis and are **diagnostic targets, not permitted label-free predictor features**. A two-stage model could predict mapped LUT demand first and learn packing overhead separately, but needs mapped training targets and held-out comparison before claiming improvement. Existing archived training netlists make that a bounded next experiment without purchasing compute or consuming reserved validation.

Two tests cover packed-cell partitioning and empty netlists. `outcome.json` preserves per-circuit formulas, source archive hashes, predictions, mapped counts and packed composition. No fits, new synthesis, promotion or generalization claim.
