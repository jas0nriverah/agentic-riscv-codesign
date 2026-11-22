# Constructive affine LUT4 bound

The SHA-256 rotate-XOR fragment and full Sum1 each admit a direct **32-LUT4 isolated network**. The fragment uses two named primary bits per output. Sum1 uses three. The 32 output functions are distinct in each case. The October isolated archive measured 32 mapped LUT4 for the fragment and contains no separate Sum1 mapping. This construction describes isolated combinational logic with free wiring and constants. It does not predict the count a mapper will produce or guarantee integrated area, routing, or timing. [Exact bit supports and archive receipt](replay.json)

The estimator derives a Boolean affine function for each output bit, using a parity of named primary input bits and a constant. Shifts with a fixed effective amount move these functions by wiring. XOR takes symmetric differences of the supports. Disjoint possible-one bit positions make the rotate ADD carry-free. Constant, equal, and complemented operands also give sound local AND/OR identities. A formula is covered only if every output is proved and each support has at most four bits. Each distinct nontrivial function gets one LUT4. Positive identity wires are free; inversions and opposite polarities are charged separately. The existing structural symbols recognize fixed shifts and disjoint rotate wiring but leave nontrivial XOR opaque. The existing semantic affine features target arithmetic identities. Neither provides this per-output GF(2) support certificate. [Prototype](../../../scripts/pace-research/affine_lut_bound.py)

| October isolated cohort | Rows | Resource-ridge MAE | Shadow MAE | Resource / shadow underestimates |
|---|---:|---:|---:|---:|
| All | 339 | 15.428 | 14.981 | 119 / 102 |
| Covered | 107 | 1.414 | 0.000 | 17 / 0 |
| Abstained | 232 | Unchanged | Unchanged | Unchanged |

The 107 covered rows represent 100 unique formulas, and their mapped counts all equaled the constructive count in this archive. Abstentions included unproved ADD carries (123 rows), nonlinear OR (47), nonlinear AND (7), variable shift amounts (5), and unsupported operations (50). The largest isolated undercount remained **351.55 LUT4** on an uncovered WikiSort multiply-and-add (635 mapped versus 283.45 predicted). A proof of affine support on one cohort provides no accuracy guarantee on other workloads or on uncovered formulas.

Replacing the isolated resource point with the bound and retaining the same median integration offset covered 27 of 70 integrated shortlist rows. **All 64 retrospective trials retained the same attempt order and winner**, including both one- and three-build budgets at every cap. The point screen also retained the same errors in the 69 rows with known predictions: five false rejects at +100 and two false accepts at +500. The bound explains the similar isolated logic demand of the SHA pair, but gives no evidence for changing the current selection rule. [Predeclared shadow protocol](protocol.json) · [Complete decision and failure records](replay.json)

## Reproduce

Use Python 3.11 and a clone containing the historical October model and synthesis commits.

```sh
python3 -B scripts/pace-research/affine_lut_bound.py --self-test
python3 -B scripts/pace-research/affine_lut_bound.py --replay \
  | cmp - results/cpu-node-pace/affine-area/replay.json
```

The software controls cover shared arithmetic shift sign bits, XOR cancellation, complemented functions, carry-free and carry-producing addition, fixed and variable shift amounts, and a five-input parity that exceeds one LUT4. The replay uses only existing settings, label and outcome archives. No mapping, hardware build, training fit, or new labels ran.
