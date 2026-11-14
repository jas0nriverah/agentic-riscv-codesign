# Paired-seed feature comparison

The bit descriptors remain harmful across three fixed seeds: the boundary panel has two cap64 false acceptances in every bit-feature fit, versus zero for counts and zero-column controls. Reject this feature expansion. Do not select a favorable seed.

| Consumed panel | Counts | Zero-column control | Bit descriptors |
|---|---:|---:|---:|
| Mixed arithmetic | 0.7230 | 0.7565 | 0.8130 |
| xxHash | 2.2718 | 2.3619 | 2.6515 |
| Synthetic addition | 0.3776 | 0.4785 | 0.6307 |
| LZ4 | 0.2625 | 0.2980 | 1.6584 |
| Boundary | 1.8868 | 2.0662 | 2.0634 |

Values: mean of three seed-specific MAEs, in packed ICESTORM_LC cells. Constants and composition remain unchanged. These are not ensemble predictions or independent data replications. No confidence intervals, significance or application-generalization claims are made from three seeds.

Nine64-tree fits, one worker,112 fixed training circuits, unchanged linear base and support. Seeds2026111501/02/03 and all three arms were frozen in510adb29 before fitting. Every saved forest exactly replays its training predictions after reload. Three artifact tests verify the full seed/arm matrix, hyperparameters, support and repeated boundary failure. Per-seed responses and every subgroup/tail/budget metric are retained in `outcome.json`; no best-run filtering.

This experiment strengthens the negative result beyond the initial single-seed failure: bit descriptors have higher mean MAE than counts on all five affected panels. The zero-column control also shows randomized dimensionality effects. It does not establish a universal ordering outside these consumed panels. The original model remains unchanged, and reserved validation circuits remain unmeasured.

Next model work should address the target's synthesis structure or training distribution rather than promote this ad hoc syntax expansion. The research loop should require a paired-seed control before crediting future small feature gains.
