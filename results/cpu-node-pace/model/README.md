# Area-model contribution on the frozen SHA pair

**The area screen changed zero selections.** Ranking the two frozen formulas by estimated cycles selects the 11-operation Sum1. The SHA-excluded and full-fit structural area screens admit both formulas at +250 LUT4, so either screen followed by cycle ranking makes the same choice. This post-freeze calculation uses stock observations and historical model inputs. The trial assigned one fixed pick to each policy before the new hardware measurements. It supplies no evidence that ML improved speedup or saved a build on this pair. [Frozen trial](../protocol.json) · [Replay receipt](shadow.json)

| Candidate | Estimated cycles saved | SHA-excluded isolated LUT4 | SHA-excluded integrated delta LUT4 | Full-fit isolated LUT4 | Full-fit integrated delta LUT4 |
|---|---:|---:|---:|---:|---:|
| Incumbent, 4 operations | 1,216,000 | 20.82 | +64.82 | 22.88 | +66.88 |
| Sum1, 11 operations | 4,073,600 | 41.65 | +85.65 | 45.76 | +89.76 |

The deployable resource-ridge model trained on 301 formulas, including SHA workload data. Its standard loader verifies the frozen artifact and source hashes before predicting both formulas directly. The separate historical SHA-excluded fold used 234 training formulas and archived the incumbent point. Sum1’s point for that fold follows exactly from the no-intercept linear model. The only nonzero resource feature is the number of logic bits, 32 for the incumbent and 64 for Sum1. Each integrated estimate adds the existing 48-core median overhead of 44 LUT4. These point estimates have no calibrated safety margin. The older incumbent selection receipt also contains a 1.388-LUT4 isolated estimate from the original predictor. [Archived fold and calibration](../../pace-cycle-selection/folds.json) · [Archived points](../../pace-cycle-selection/points.json)

For the separate 300-tree base model, the incumbent occurs once in the 1,665 training formulas and **ten** training rows share its exact 217 selected features. Sum1 has zero exact formula matches. Its 336-feature vector is absent from all seven descriptor sources searched by the existing workload replay, so its selected-feature overlap and base-model point are unknown. The pinned native descriptor uses AppleClang Yosys executable hash `1222a95c…5544cf`; the PACE Linux executable is `33569d3b…8d38c`. At the time of this first comparison, the available Python environment differed from the base model's pinned NumPy and SciPy versions and lacked XGBoost. A later PACE run provisioned the pinned libraries and compiled the release Yosys revision for Linux. It recovered all 67 available SHA vectors exactly and produced a separately identified 34.86-LUT4 base estimate for Sum1. [Exact-source comparison](../portable-inference/exact-source/README.md) The pairwise comparison above uses the CPU-portable structural predictor throughout. [Frozen base model metadata](../../../models/base/model.json) · [Linux tool pins](../setup/tools.json)

From the repository root, replay using Python 3.11 with NumPy, SciPy, scikit-learn and joblib installed. The recorded replay used NumPy 2.4.6, SciPy 1.17.1, scikit-learn 1.9.1 and joblib 1.6.0. It requires Git object `b64716a2b94b332fdbced677869620bb949c073d` for the historical model and cached input files.

```bash
OPENBLAS_NUM_THREADS=1 python scripts/pace-research/sha_area_shadow.py | cmp - results/cpu-node-pace/model/shadow.json
```
