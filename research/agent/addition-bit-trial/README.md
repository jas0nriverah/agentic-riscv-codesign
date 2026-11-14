# Constant-bit residual ablation: rejected

Adding RV32 immediate-bit and shift descriptors did not improve the model reliably. The boundary panel acquires two cap64 false acceptances (0→2), while xxHash and LZ4 accuracy worsen. The existing predictor remains unchanged.

| Consumed panel | Existing MAE | Augmented MAE |
|---|---:|---:|
| Constants | 0.0411 | 0.0411 |
| Composition | 0.3145 | 0.3145 |
| Mixed arithmetic | 0.8244 | 0.8214 |
| xxHash | 2.2361 | 2.6475 |
| Synthetic addition | 0.4775 | 0.4697 |
| LZ4 | 0.1313 | 1.7330 |
| Addition boundary | 1.8614 | 2.1704 |

Units: packed ICESTORM_LC cells. These are reused development panels, not independent transfer estimates. Synthetic-addition subgroup and tail regressions remain despite its slightly lower pooled MAE.

The experiment freezes the112 training circuits, positive linear base,64-tree residual settings, inference domain and supported cases. It adds five label-free descriptors to the eight semantic counts: exact-domain indicator, RV32 constant popcount, trailing-zero count, sign bit and shift amount. A single residual forest is fitted with one worker. Outside the addition domain, original responses are preserved. The saved artifact has a13-input residual and8-input linear base; it requires this experiment's inference path and is not a drop-in production checkpoint.

Plan and implementation were committed as9928abc5 before fitting. An initial unit-test literal exceeded the formula parser's RV32 range; the test was corrected to compare valid signed/unsigned encodings of−1, with no feature or experiment change. Four descriptor tests pass. Saved residual predictions replay exactly on training inputs. Reference response identity and support were independently checked across all panels. `outcome.json` retains every subgroup and budget regression; no fresh labels or reserved validation circuits were used.

Conclusion: do not promote this feature expansion or claim it resolves signed-boundary underprediction. More syntax features can fragment a small training set; this experiment does not isolate fragmentation as the cause. A future comparison should test a structurally informed target or constrained model rather than treating this negative result as justification for more arbitrary features.
