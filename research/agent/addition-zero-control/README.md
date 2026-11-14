# Zero-information feature control

Appending five constant-zero columns changes the fitted ExtraTrees predictions despite unchanged training labels, hyperparameters and seed. The control improves boundary MAE more than the meaningful bit-feature experiment, without using any new information. This shows why a single feature-ablation run cannot establish that an improvement comes from the added descriptors.

| Panel | Eight-count reference | Five-zero control | Five bit descriptors |
|---|---:|---:|---:|
| Mixed arithmetic | 0.8244 | 0.8066 | 0.8214 |
| xxHash | 2.2361 | 2.2968 | 2.6475 |
| Synthetic addition | 0.4775 | 0.4828 | 0.4697 |
| LZ4 | 0.1313 | 0.1955 | 1.7330 |
| Boundary | 1.8614 | 1.6997 | 2.1704 |

Values are MAE in packed ICESTORM_LC cells on consumed panels. Constants and composition predictions remain unchanged. All32/64/128 budget-error counts match the reference for the zero control; the bit-feature model introduced two boundary cap64 false acceptances. The zero control nevertheless fails subgroup and tail nonregression checks, so it is not promoted.

One64-tree residual fit, one worker, no new labels. The112 training circuits, linear base, support bounds and syntax routing remain fixed. Plan committed asf8386d02 before fitting. Three artifact tests verify that no tree splits on an appended zero column, hyperparameters/linear coefficients/bounds match, support is unchanged and every standard budget endpoint is preserved. The experiment driver also verifies saved training-prediction replay.

Interpretation: dimensionality changes can perturb randomized fitting even when the extra columns contain no information. This does not prove all degradation from meaningful descriptors is random, nor establish seed-averaged performance. A defensible next feature comparison needs paired seeds and this zero-information control, with all negative outcomes retained. No broad hyperparameter sweep is justified by these results. Reserved validation circuits remain unused.
