# Heatshrink decoder: frozen baseline measurement

The unchanged1937-row packed-area baseline predicts the previously selected13-circuit sample accurately. This is a baseline measurement, not a new model improvement.

| Endpoint | Result |
|---|---:|
| MAE, packed cells | 0.15978 |
| MAPE, positive measured targets | 0.59679% |
| Worst underprediction | 1.94000 |
| Worst overprediction | 0.04333 |
| False accepts / rejects at32,64,128 | 0 / 0 at each cap |
| Source RTL comparisons passed | 4,628 |

MAPE is the mean of `100 × abs(predicted − measured) / measured` over all13 targets; there are no zero denominators. Eight targets measure only two packed cells. The five larger targets have MAE0.39667. The small, structurally simple sample limits generalization and makes a headline MAPE insufficient by itself.

The largest miss is `addi(or(in0,in1),1)`: measured66 cells, prediction64.06. It is correctly rejected at cap64, only0.06 prediction units above that boundary. Retain it as a consumed risk diagnostic; do not infer a calibrated safety margin from this observation.

The sample exactly matches the original heatshrink applicability selection, without reranking by predicted gains. Source revision7d419e1fa4830d0b919b9b6a91fe2fb786cf3280 and compiled-ELF identity are inherited from the retained source audit. Plan committed at2fdb9c68; all13 predictions committed atf247a9e4 before labels. One fixed300-tree fit,217 features, one worker,13 new synthesis/pack measurements; prior consumed baseline predictions replay exactly. `audit.json` verifies frozen identities, every archived netlist/log count and all reported metrics.

This is static extraction from one compiler configuration, not application execution, runtime-weighted error, routed CPU area or speedup. Both existing specialists are inapplicable to this sample. These labels are now consumed development evidence and must not be reused as independent validation after tuning.

Research decision: do not assume absent structural training support implies poor predictions. This measured baseline is already strong on the selected application sample. Future acquisition should target demonstrated errors or new application diversity while preserving this baseline and its budget classifications.

Replay `heatshrink_baseline.py prepare`, `freeze`, `test` in a checkout without completed outputs, retaining prediction-before-label order. No production model promotion.
