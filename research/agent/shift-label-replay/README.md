# Historical variable-shift labels reproduce

Remeasure the four original/targeted training formulas matching `sll(in0,addi(in1,k))` with the current synthesis/packing pipeline. Every packed label reproduces exactly.

| Offset | Stored packed cells | Fresh packed cells | Fresh LUT4 | Fresh carry cells |
|---|---:|---:|---:|---:|
| −1 | 163 | 163 | 160 | 3 |
| −11 | 163 | 163 | 160 | 3 |
| −8 | 160 | 160 | 158 | 0 |
| 2 | 161 | 161 | 158 | 2 |

The separately checked offset4-equivalent application circuit uses **176 LUT4 + 1 carry**, packing to 179 cells. The cost gap therefore appears in mapped logic, not merely an inconsistent packed-cell conversion. This evidence rules out drift for these four historical labels, not for the entire dataset. The earlier feature check also showed that equivalent offsets already have identical selected features, so canonicalization cannot fix the shared prediction error.

A global additive correction would distort examples whose current labels are already correct. The next bounded experiment should cover low-five-bit offset classes and distinguish mapped-cost variation from generalization across operand compositions. All existing examples and the jsmn circuit are consumed development evidence; fresh validation must avoid claiming equivalent modulo32 variants as independent tests.

Four one-worker target syntheses and pack jobs, 1,424 sampled RTL comparisons, no fitting. Counts agree with archived packed netlists and utilization logs. [Expected labels](plan.json), [replay outcomes](outcome.json). This is a measurement-consistency audit, not a model accuracy improvement or a complete formal synthesis-equivalence proof.
