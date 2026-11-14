# Shift-class coverage transfer

Add 28 measured offset residues to the original 1,937 fitting rows; exclude the four residue classes already represented by same-shape training examples. Keep the original 217 features, 300-tree ExtraTrees parameters and one worker. Compare against an exact-replay control, with 1,965 candidate fitting rows.

| Fresh changed-composition test | Control MAE | Coverage MAE |
|---|---:|---:|
| All16 circuits | 14.4077 | 7.4671 |
| Left shift of XOR input | 22.8442 | 20.9946 |
| Left shift of added inputs | 7.3883 | 7.5150 |
| Logical right shift | 18.3225 | 0.1867 |
| Arithmetic right shift | 9.0758 | 1.1721 |

Worst underprediction falls 22.9667→21.2483; neither arm overpredicts this fresh panel. **Reject promotion:** the second subgroup worsens, and consumed `maximum-validation` cap64 false acceptances rise from one to two. Both fresh arms have zero errors at caps32/64/128, but all measured targets are 172–203 cells, so this is not a near-budget stress test.

Consumed-panel aggregate MAE improves throughout, including jsmn 2.2171→1.0479. That jsmn improvement is **not independent application transfer**: its previously missed offset−92 circuit is semantically equivalent to the newly fitted residue4. The improved fresh right-shift results are more informative than re-scoring that consumed circuit, but still cover four related synthetic templates.

Fresh selection excludes recorded direct-shift/addi-count expressions after modulo32 normalization, as well as exact formulas. This does not prove absence of every possible semantic equivalence. Plan commit `110763b5`; predictions and fitting-source hashes commit `beb88d9e` before evaluation measurement. Two fits, 16 fresh target syntheses/pack jobs plus feature extraction, and 5,696 sampled RTL checks. The 32-class training map is reused without new labels. Original control predictions exactly replay prior panels; [archive-backed audit](audit.json) retains the rejection.

Run `shift_coverage.py prepare`, `freeze`, `test` in a clean checkout without completed outputs, committing predictions before test measurement. No production model changed. Next work must preserve near-budget comparison behavior while adding shift coverage; this fresh panel is now consumed development evidence.
