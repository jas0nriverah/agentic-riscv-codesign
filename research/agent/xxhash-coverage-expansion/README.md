# Bounded application coverage expansion

**Fresh same-application gain, but reject global replacement.** The16 consumed xxHash labels expand training64→80 rows. All16 remaining normalized-new candidates from the original pool were reserved; none were selected using candidate performance.

| Fresh within-application endpoint | Original fallback | Expanded residual |
|---|---:|---:|
| Packed-cell MAE | 183.54297 | 8.16132 |
| Worst underprediction | 1271.21875 | 32.94138 |
| Worst overprediction | 31.03125 | 15.12069 |
| Cap32 false rejections | 2 | 0 |
| Cap64 false acceptances | 6 | 1 |
| Cap128 false acceptances | 2 | 0 |

Expanded residual improves MAE95.55%; every root-operation subgroup, both tails and recorded budget counts are no worse than the old fallback on this fresh-label panel. All16 feature vectors are inside the expanded coordinate ranges; this is not calibrated support. One cap64 false acceptance remains. The simpler expanded forest has lower MAE6.99512 but introduces three cap32 false acceptances, a cap128 false rejection and worse overprediction; retain that failed alternative.

## Consumed preservation checks

| Earlier panel | Frozen specialist MAE | Expanded residual MAE |
|---|---:|---:|
| Constant transfer | 0.04105 | 0.05454 |
| Changed compositions | 1.15921 | 8.51428 |

Both earlier panels worsen. The composition replay also adds cap64 false rejections. This rules out global replacement despite the large application improvement. Complete per-arm subgroup, tail and budget failures are retained in `audit.json`.

Plan committed atb3cc4963; predictions/models at18e31638 before labels. Three fixed fits,one worker,16 new synthesis/pack labels and5,696 sampled RTL comparisons. Features were already extracted for the complete application pool; no fresh labels entered training. Audit verifies frozen/training hashes, saved candidate predictions, support routing, packed netlist counts and logs. Root-operation groups replace arbitrary four-row groups for this application sample.

These are new labels within an already consumed application source, **not independent application transfer**. Original xxHash test labels are now training; the remaining16 are consumed after this evaluation. No production promotion. Next test explicit domain routing/preservation and retain abstention outside demonstrated coverage; a final candidate needs another fresh application evaluation.
