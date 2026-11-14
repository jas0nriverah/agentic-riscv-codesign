# Structural routing features: remaining regressions persist

Adding constant-bit and shift descriptors to the depth2 gate changes which expert it selects but does not fix the LZ4 or xxHash-underprediction failures. It also reintroduces synthetic-addition overprediction regressions. The predictors themselves are unchanged.

| Panel | Current MAE | Semantic-only gate | Structural gate |
|---|---:|---:|---:|
| Mixed arithmetic | 0.8244 | 0.8244 | 0.7883 |
| xxHash | 2.2361 | 2.2341 | 2.2341 |
| Synthetic addition | 0.4775 | 0.4621 | 0.3865 |
| LZ4 | 0.1313 | 0.3600 | 0.3600 |
| Boundary | 1.8614 | 0.8107 | 0.8123 |

MAE units: packed ICESTORM_LC cells. All standard subgroup32/64/128 budget-error counts are unchanged. Constants and composition stay identical. Lower panel averages cannot erase the declared subgroup/tail regressions.

One gate fit on the same48 training-only cross-fit examples, fixed depth2/minimum leaf8/seed2026111504. Inputs are eight semantic counts plus domain indicator, constant popcount, trailing-zero count, sign bit and operand shift. Planfa2397e3 precedes fitting. No evaluation labels train the gate; the broader experimental sequence is nevertheless informed by consumed evaluation outcomes and is not independent validation.

Two artifact tests replay every saved gate score and verify input dimensions, depth, standard budget counts and nonpromotion. The full learned tree and all selected experts are retained in `outcome.json`. No new synthesis or area-predictor fits. This specific feature expansion is not promoted and does not justify increasing tree depth based on test failures.
