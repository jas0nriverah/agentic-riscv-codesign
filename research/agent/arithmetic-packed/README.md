# Targeted packed-arithmetic coverage

Adding 16 measured arithmetic circuits to the same 1,937-row training population reduces fresh-panel MAE **13.574 → 2.132 packed cells (84.29%)**. Both arms use the same selected 217 features and fixed 300-tree ExtraTrees settings. No hyperparameter search or routing is used.

| Fresh evaluation (16 circuits) | Control | Added coverage |
|---|---:|---:|
| Mean absolute error | 13.574 | 2.132 |
| Worst underprediction | 27.707 | 6.007 |
| Worst overprediction | 11.593 | 1.473 |
| False acceptances, cap128 | 3 | 0 |
| False acceptances, cap32 / cap64 | 0 / 0 | 0 / 0 |
| False rejections, all three caps | 0 | 0 |

All four fresh subgroup MAEs improve: 8.019→2.439, 24.358→4.718, 11.844→1.083, and 10.074→0.288. The fresh-panel gate passes. Training and evaluation formulas were selected before measurement against 12,412 recorded formulas; alternating previously unused shift values define the two groups. Exact-new formulas are related templates, not an independent application distribution.

| Consumed panel | Control MAE | Coverage MAE |
|---|---:|---:|
| QOI | 1.7485 | 1.4020 |
| Earlier validation | 2.3535 | 1.9377 |
| Parameter expansion | 2.3702 | 1.8323 |
| Structural transfer | 8.7688 | 2.7846 |
| Previous fresh panel | 7.9825 | 1.4067 |

All consumed-panel budget-error counts improve or remain unchanged. However, three subgroup MAEs regress: earlier comparison composition 7.204→7.454, earlier add/arithmetic-shift 0.103→0.129, and previous XOR/mask 0.0225→0.0242. QOI still has two cap32 and five cap64 false acceptances; the previous fresh panel retains one cap64 false acceptance. No production promotion: a new application-level test and remaining subgroup/budget work are needed.

Evidence: plan committed at `714e6c74`; both fresh prediction arrays committed at `ef2e813c` before test measurement. The 217-feature control exactly replays all five earlier panels. All 32 circuits passed 11,392 sampled source-RTL comparisons. Archived packed netlists and logs independently agree with all 32 labels. Hashes, the fresh gate, and remaining subgroup regressions are in [audit.json](audit.json). Packing uses the same pinned nextpnr binary and iCE40 HX8K/CT256 settings as earlier experiments. This measures isolated packed cells, not placement, timing, CPU integration or exhaustive equivalence.

Reproduce each stage once in a clean checkout without completed outputs:

```sh
.venv/bin/python research/agent/arithmetic_packed.py prepare
.venv/bin/python research/agent/arithmetic_packed.py train
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python research/agent/arithmetic_packed.py freeze
# Commit the prediction freeze before acquiring test labels.
.venv/bin/python research/agent/arithmetic_packed.py test
```

Bounded compute: two fixed fits, one worker, 16 training plus 16 evaluation target syntheses and packing jobs; feature extraction also uses the existing synthesis-backed pipeline. Completed artifacts are protected against overwrite. The next test should change compositions or use a new application rather than extrapolating these template gains.
