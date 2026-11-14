# Carry-prefix failure diagnosis

Archived netlists confirm that the failed linear relation crosses distinct mapping regimes. No new synthesis, fitting or validation was performed.

| Consumed cases | Mapped LUT4 / carry | Packed cells | Expert error |
|---|---:|---:|---:|
| Direct subtraction, three even constants | 62 / 30 | 65 | 0 |
| Left-shift subtraction, three even constants | 60 / 29 | 63 | +1 |
| Direct subtraction, 30 trailing ones | 31 / 0 | 33 | +2 |
| Left-shift subtraction, 30 trailing ones | 30 / 0 | 32 | +2 |
| XOR subtraction, 30 trailing ones | 32 / 0 | 34 | +2 |
| Right-shift subtraction, 30 trailing ones | 29 / 0 | 31 | 0 |

The long-prefix cases have no mapped or packed carry cells. An affine trailing-one cost extrapolation misses this regime in three forms. Even constants before the left shift also need a different relation than the current group intercept. These are observations on consumed data, not universal cost laws.

Packing is a separate target: right-shift even cases all occupy 61 cells despite mapped LUT counts of 57–58 and packed carry-enabled counts of 29–30. Predicting raw LUT count alone therefore does not determine occupied logic cells.

Next experiment should distinguish effective operand width, constant parity and carry-chain elimination, fit using development data only, and freeze new predictions before measurements. Retain the full subgroup, tail and budget-error gate; do not promote the current expert.

Reproduce from repository root:

```sh
.venv/bin/python research/agent/reverse_bit_netlist_audit.py
```

The audit hashes both archives and frozen results, reads all 16 original mapped/packed netlists, and checks packed counts against every recorded label. It does not change any frozen experiment.
