# Equal-budget acquisition comparison

Both policies add 16 measurements to the same 1,953-row coverage model. The disagreement policy selects one maximum-disagreement circuit per composition/shift stratum; the comparator selects one seeded random circuit per identical stratum. The policies share five examples, so 27 unique training measurements serve both. All selections preceded labels; 16 reserved validation circuits never enter selection or fitting.

| Fresh reserved panel | Coverage baseline | Disagreement | Stratified random |
|---|---:|---:|---:|
| MAE, packed cells | 11.0204 | 4.2867 | 3.8287 |
| Worst underprediction | 13.2867 | 6.1967 | 6.4533 |
| Worst overprediction | 33.3100 | 27.0533 | 15.9200 |
| Cap64 false accept / reject | 1 / 1 | 1 / 1 | 0 / 0 |
| Cap128 false accept / reject | 1 / 1 | 0 / 0 | 0 / 0 |
| Cap32 false accept / reject | 0 / 0 | 0 / 0 | 0 / 0 |

Both candidates improve every fresh subgroup relative to the coverage baseline and pass the reserved-panel gate. Random selection has lower aggregate error and fewer budget errors than disagreement selection in this single pilot. Disagreement has lower worst underprediction and wins three subgroup means, while random wins the first subgroup substantially. **No active-learning superiority claim is supported.** A single stratified-random seed and related template panel do not establish general superiority of either selection policy.

**Neither model is promoted.** Consumed-panel replay exposes new mistakes: on the previous `maximum-validation` panel, cap64 false acceptances rise from one to two with disagreement and from one to four with random selection. Disagreement worsens aggregate MAE on three earlier panels; random worsens QOI (1.4020→1.4144) and the previous fresh panel (1.4067→1.4752). Fresh-panel gains do not erase these failures. [All consumed metrics](consumed-metrics.json).

Plan commit `a3bca756`; paired fresh predictions committed at `3a7c0ce4` before test measurements. Four fixed 300-tree fits (original, coverage, active, random), 217 features, one worker, 43 target syntheses and packing jobs plus synthesis-backed feature extraction. Original and coverage predictions reproduce earlier consumed panels exactly. All 43 circuits pass 15,308 sampled RTL comparisons; archived packed netlists and utilization logs agree with every label. [Active audit](active-audit.json) and [random audit](random-audit.json) verify fresh metrics and source hashes.

Reproduce `acquisition_comparison.py prepare`, `train`, `freeze`, `test` in a clean checkout without completed outputs, committing predictions before test measurement. Audit with `audit_packed_trial.py research/agent/acquisition-comparison --candidate active --reference coverage` (or `random`). Targets are isolated iCE40 packed cells, not routed CPU resources. Next work should investigate the shared new cap64 failures before further selection-policy tuning; the current reserved panel is now consumed development evidence.
