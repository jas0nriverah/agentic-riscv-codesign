# Fresh pre-LUT residual validation

**Strong fresh accuracy gain; strict forest tail gate still fails.** Predictions and measurement selections were frozen before labels for16 normalized-new circuits using constants511,1023,−512,−1024 across four related forms.

| Fresh endpoint | Count forest | Supported positive | Supported residual |
|---|---:|---:|---:|
| Packed-cell MAE | 0.448242 | 0.329391 | 0.041054 |
| Worst underprediction | 0 | 0.768610 | 0.253206 |
| Worst overprediction | 1.421875 | 0.308997 | 0.006269 |
| Cap32/64/128 false acceptances/rejections | 0 | 0 | 0 |

Residual MAE improves90.84% against the count forest and87.54% against the positive model. Every subgroup improves against both. It passes all endpoints against the positive model, but fails the forest comparison's worst-underprediction endpoint. The forest overpredicts every case; the residual removes most bias but introduces a small underprediction. Preserve that tradeoff rather than silently changing the gate. No production promotion.

## Prospective measurement selections

Both four-circuit selections were frozen before labels. Revealing those measured labels reduces residual workflow MAE to0.010228 for disagreement and0.040691 for boundary proximity. This is measurement-assisted error reduction, not an improved learned predictor. All raw predictions already have zero budget mistakes, so this panel cannot establish which policy prevents feasibility errors. Full validation collected all16 labels; four is the simulated deployment allowance per policy, not the total experiment cost.

Plan committed at0f85ba7e; predictions, saved models, feature evidence and policies atd77c689d before full synthesis. Three fits on64 consumed training circuits,16 partial-synthesis feature extractions,16 synthesis/pack labels,one worker and5,696 sampled RTL comparisons. Features require partial synthesis; no synthesis-free latency claim.

`audit.json` checks frozen hashes, packed netlist/log counts, every model prediction from saved artifacts, and byte-identical RTL between feature extraction and measurement. Both full comparison gates and all policy outcomes are retained. These are related-template parameter-transfer results, not independent applications, CPU speedup or statistical safety certification. The16 labels are now consumed for future model revisions.

Next freeze the unchanged candidate on a genuinely different composition/application panel, preserving both reference models and the strict tail/budget checks. Do not tune on these newly consumed results and reuse them as fresh validation.
