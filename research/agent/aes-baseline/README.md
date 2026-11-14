# New AES application: baseline and measurement-policy comparison

The unchanged1937-row baseline has one cap64 false acceptance on the new11-circuit sample. Both frozen boundary-priority policies select it; the seeded random selection misses it.

| Baseline endpoint | Result |
|---|---:|
| Packed-cell MAE | 3.85890 |
| MAPE over11 positive measured targets | 13.82585% |
| Worst underprediction | 26.58000 |
| Worst overprediction | 0.09000 |
| Cap64 false acceptances | 1 |
| Other cap32/64/128 errors | 0 |

The largest miss is `sub(addi(0,-16),in0)`: measured65 cells, predicted38.42. It incorrectly fits cap64 according to the model. Only one target in this sample measures two cells, unlike the simpler heatshrink sample. Do not pool those application MAPEs without reporting population differences.

| Frozen four-selection policy | Absolute error captured | Cap64 false acceptance caught |
|---|---:|---:|
| Boundary priority | 34.18000 | 1 / 1 |
| Diverse boundary priority | 34.18000 | 1 / 1 |
| Seeded random | 11.49333 | 0 / 1 |

Boundary and diverse policies make identical selections here. The random result uses one seed20261114; it is not the expected outcome over random seeds or proof of statistical superiority. All11 labels were measured to score both selected and missed errors. This is a prospective measurement-selection comparison, not a retrained-model accuracy gain or production fallback deployment. A cap-specific error can lie far from its violated cap; this example is selected by distance to the nearest of all three declared caps, not by calibrated cap64 risk.

Source: [tiny-AES-c](https://github.com/kokke/tiny-AES-c/tree/23856752fbd139da0b8ca6e471a13d5bcc99a08d), retained with its Unlicense. RV32IM/ILP32 GCC15.2 O2, AES128 with CBC/ECB/CTR enabled. The binary is disassembled only; memcpy uses a dummy link address. No cryptographic correctness, full application execution, dynamic hotness, CPU timing or speedup claim. Four-operation extraction yields13 unique formulas;11 are absent from recorded normalized history, and all11 are selected without predictions or labels.

Plan/source commit5bbd07da; predictions and all policy selections committed at78473c0e before labels. One fixed300-tree,217-feature fit, one worker,11 new synthesis/pack measurements;3,916 source RTL checks pass. Prior consumed baseline predictions replay exactly. Archived netlist/log counts, aggregate metrics, policy hashes and exact selection replay were verified. `policy-audit.json` retains all row-level predictions and remaining errors.

This new application provides a useful failure case and supports further prospective policy evaluation. Its labels are now consumed development evidence. Next model work should diagnose constant-minus-input coverage and retain AES/heatshrink budget endpoints, with fresh validation after any training change. No model promotion.
