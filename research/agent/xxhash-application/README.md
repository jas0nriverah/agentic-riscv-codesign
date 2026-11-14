# Held-out xxHash32 application: coverage audit

**The current pre-LUT expert covers0 of41 extracted computations.** All candidates fall outside at least one training coordinate range and therefore use the unchanged count forest. There is no residual-model application accuracy gain to claim.

| Inventory | Count |
|---|---:|
| Complete static candidate pool | 41 |
| Absent from normalized recorded history | 32 |
| Hash-selected target-measurement sample | 16 |
| Inside frozen training ranges | 0 |
| Fallback forest predictions | 41 |

Source: [xxHash v0.8.3](https://github.com/Cyan4973/xxHash/tree/e626a72bc2321cd320e953a0ccf1584cad60f363), pinned revisione626a72bc2321cd320e953a0ccf1584cad60f363. The unmodified header and BSD2-Clause license are retained. A small wrapper exposesXXH32 with64-bit and streaming variants disabled. RV32IM/ILP32 GCC15.2,O2; static four-instruction candidate extraction with uniform instruction counts. The ELF is archived and only disassembled, never executed; memcpy has a dummy address. No hash-correctness, runtime-frequency, CPU timing or speedup claim.

Inventory and first16 normalized-new formulas by SHA256 were committed ata0f93e71 before model predictions or target labels. The full41-case partial-synthesis feature pass took17.71seconds on one worker,zero fits. `coverage.json` retains every formula, feature vector, prediction, support decision and source/model/tool hashes. The entire pool is reported, including constants and unfamiliar multiplication/composition cases; none were filtered using predicted performance.

## Measured application failure

All16 originally selected circuits now have verified labels. Every model arm is the same fallback prediction; there is no residual benefit.

| Endpoint | Measured result |
|---|---:|
| Packed-cell MAE | 260.87109 |
| MAPE over16 positive targets | 525.52212% |
| Worst underprediction | 1272.28125 cells |
| Worst overprediction | 32.375 cells |
| Cap32 false rejections | 4 |
| Cap64 false acceptances | 4 |
| Cap128 false acceptances | 4 |

The same four multiplication circuits cause the cap64 and cap128 false acceptances. Their actual areas are702,729,1334 and1335 cells; predictions are61.78–62.72. The64-row reverse-subtraction training set cannot support these operations. Tiny constant targets also amplify MAPE, so both absolute error and budget decisions are retained rather than using MAPE alone.

Predictions were committed atc981d9e8 before labels. Zero fits,16 full synthesis/pack measurements,one worker and5,696 sampled RTL comparisons. `audit_xxhash_validation.py` independently replays all predictions, verifies feature/measurement RTL identity, compares packed netlist counts with logs, checks source hashes and recomputes every reported metric. No selected cases were dropped or replaced.

These labels are now consumed if used for development. This application failure limits the earlier synthetic gains; no production promotion. Coordinate-range fallback preserves the forest's behavior but does not make it accurate or safe. The next workflow should explicitly abstain or request measurement for unsupported computations, count that measurement cost, and expand training coverage before another independent application test.
