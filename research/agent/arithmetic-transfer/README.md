# Arithmetic composition transfer

The unchanged coverage model improves mean error on 16 new changed-composition circuits, but **fails the prespecified subgroup gate**.

| Fresh panel | Control | Added arithmetic coverage |
|---|---:|---:|
| MAE, packed cells | 8.7192 | 5.3875 |
| Worst underprediction | 27.7400 | 14.5800 |
| Worst overprediction | 0.3533 | 6.6033 |
| Cap128 false acceptances | 2 | 1 |
| Cap32 / cap64 false acceptances | 0 / 0 | 0 / 0 |
| False rejections, all caps | 0 | 0 |

| Changed composition | Control MAE | Coverage MAE |
|---|---:|---:|
| Shifted add followed by add | 1.5108 | 3.4892 |
| Shifted subtract followed by subtract | 23.9367 | 13.7967 |
| Shifted add minus XOR | 7.6700 | 2.5592 |
| Offset input minus arithmetic shift | 1.7592 | 1.7050 |

The first subgroup regresses and worst overprediction increases. Retain the negative result; no production promotion. This is broader than the preceding parameter-only panel, but still related synthetic arithmetic, not an independent application benchmark. The remaining cap128 false acceptance also prevents treating predicted area as verified feasibility.

Training is unchanged: control 1,937 rows, coverage 1,953 rows, selected 217 features, fixed 300-tree ExtraTrees. Two fits, one worker, 16 new target syntheses/packing jobs; synthesis-backed feature extraction is additional. Both models exactly replay all earlier consumed-panel predictions. Plan commit `ce58cd5b`; paired prediction freeze `8631ce00`, before labels. All circuits pass 5,696 sampled RTL checks. Archived netlist cell counts and pack logs agree with all labels. Target remains isolated iCE40 packed cells, not placed/routed CPU resources.

Reproduce stages with `research/agent/arithmetic_transfer.py prepare`, `freeze`, then `test` in a clean checkout without completed outputs. Commit predictions before acquiring evaluation labels. Audit without training or native jobs:

```sh
.venv/bin/python research/agent/audit_packed_trial.py research/agent/arithmetic-transfer
```

[Machine-readable audit](audit.json) independently recomputes errors and budget counts, checks source hashes and archived packing counts, and records the rejection reason. Next work should address the shifted-add/add regression while preserving the other gains; selecting a remedy on this panel consumes it for development and requires another frozen fresh evaluation.
