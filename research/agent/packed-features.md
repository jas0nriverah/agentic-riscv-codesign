# Packed-area feature comparison

Two 300-tree ExtraTrees fits use identical 1,937 training circuits and packed-cell labels. Only the input changes: the existing 217 LUT-selected features versus all 336 cached features. The 217-feature control exactly reproduces earlier predictions on all five panels.

| Consumed evaluation panel | Circuits | MAE: 217 features | MAE: 336 features |
|---|---:|---:|---:|
| qoi | 51 | 1.7485 | 1.8807 |
| packed-validation | 16 | 2.3535 | 1.9690 |
| packed-expansion | 16 | 2.3702 | 1.9196 |
| packed-structural | 16 | 8.7688 | 9.0469 |
| maximum-validation | 16 | 7.9825 | 8.6675 |

**Decision: do not replace the selected-feature model.** On the latest 16-circuit panel, cap64 false acceptances increase from 1 to 3, while false rejections decrease from 3 to 2. Both models retain four cap128 false acceptances. Full features also worsen worst underprediction on QOI and both structural panels. Better interpolation on earlier templates does not resolve structural transfer.

This is retrospective development analysis, not fresh validation. These panels are already consumed, and related synthetic templates are not independent application samples. The target is isolated iCE40 packed logic cells, not routed CPU area or timing. No runtime model is promoted.

Reproduce in a clean checkout without the result file: `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python research/agent/packed_features.py`. The script refuses to overwrite results. Compute: two fixed fits, one worker, 13.72 seconds locally; cached feature extraction, no new packing or synthesis. Full predictions, labels, subgroup errors, budget counts and source hashes are in [packed-features.json](packed-features.json).

Next experiment: inspect the repeated shifted add/sub failures against training coverage before designing additional measured training examples. Freeze any revised candidate before evaluating newly generated circuits; evaluate every existing panel descriptively to expose regressions.
