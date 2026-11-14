# Graph-feature development ablation

**Reject the current graph augmentation.** A fixed64-tree ExtraTrees model with four pre-LUT cell counts outperforms the same model augmented with1,024 graph features on both grouped splits.

| Development split | Count-only MAE | Graph-augmented MAE | Cap32 false rejections |
|---|---:|---:|---:|
| Hold out each constant across forms | 0.78711 | 1.03906 | 1 → 2 |
| Hold out each structure across constants | 1.06104 | 1.51270 | 4 → 4 |

No arm has false acceptances in this small panel. Under constant holdout, graph features worsen all four subgroup MAEs and worst overprediction1.00→3.625. Under structure holdout, three subgroup MAEs and worst underprediction1.00→2.484 worsen, despite a better right-shift subgroup and overprediction tail. All metrics/predictions/fold memberships remain in `outcome.json`; independently recomputed failures are in `audit.json`.

Plan and implementation committed at876d87db before fitting. Sixteen fits,one worker,0.260seconds,zero new measurements and no tuning. Each fold trains on12 and predicts4; every circuit is held out once per split. Source hashes and parameters are frozen. These are **consumed development data**: representation design already used their labels, so grouped predictions are not independent validation. No model promotion.

The result shows that resolving a feature collision is insufficient for predictive improvement. High dimensionality and small training coverage are plausible explanations, not established causes. Next compare a compact, interpretable graph descriptor set or training-fold-only dimensionality reduction on broader consumed training data before spending on fresh validation. Preserve this unsuccessful full-graph arm as an ablation.
