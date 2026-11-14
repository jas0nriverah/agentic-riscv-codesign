# Training-example retrieval for area prediction

A fixed nearest-neighbor residual improves boundary MAE substantially but worsens three other panels. It is not a replacement for the current predictor.

| Consumed panel | Forest residual MAE | Retrieved residual MAE |
|---|---:|---:|
| Mixed arithmetic | 0.8244 | 0.7143 |
| xxHash | 2.2361 | 2.9087 |
| Synthetic addition | 0.4775 | 0.8503 |
| LZ4 | 0.1313 | 0.8668 |
| Boundary | 1.8614 | 0.8168 |

Units: packed ICESTORM_LC cells. Boundary MAE falls56.1%, but subgroup/tail regressions remain even there. Constants and composition are unchanged. The complete subgroup and budget metrics are retained; this does not establish independent improvement.

[TabR (ICLR2024)](https://proceedings.iclr.cc/paper_files/paper/2024/hash/4ef594af0d9a519db8fb292452c461fa-Abstract-Conference.html) motivates using training examples' features and labels in tabular prediction. Its learned neural retrieval mechanism differs from this deliberately simple non-neural control; no replication or comparison to its published scores is claimed.

The fixed rule retrieves three nearest training circuits in eight semantic-feature dimensions, normalized by training-only population standard deviations. Zero-variance scales are1. Residuals to the frozen positive linear base are inverse-distance weighted; exact feature matches are averaged across all matches. All112 existing training rows are eligible, and current evaluation formulas are explicitly excluded. The original syntax routing and supported cases are preserved. No measured target is available to query selection. Every neighbor index, distance and weight is saved for explanation.

Plan16a2e9cc was committed before evaluation. No fitted embedding, k search, new forest fits or synthesis. Four tests check exact matches, inverse-distance arithmetic, target-independent selection and invalid inputs. This post-hoc evaluation uses consumed panels; the reserved16 circuits remain untouched. Do not choose forest versus retrieval per test case using known errors. A future learned or structural gate would require training-only selection and fresh validation.
