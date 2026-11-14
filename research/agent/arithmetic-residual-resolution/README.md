# Arithmetic residual resolution

One 64-tree fit reduces the arithmetic residual forest's minimum leaf size from two training rows to one. The 80 training circuits, linear base, feature bounds, seed, other experts and routing are unchanged. The plan was committed before fitting (`6ec346a1`).

| Consumed evaluation panel | Reference MAE | Candidate MAE | Change |
|---|---:|---:|---|
| xxHash, 16 circuits | 2.23613 | 0.90127 | 59.69% lower |
| LZ4, 6 circuits | 0.13135 | 0.01405 | 89.31% lower |
| Remaining five panels, 80 circuits | — | — | Predictions unchanged |

Units are packed FPGA cells. All 102 saved responses retain their support status. Every existing subgroup passes the recorded MAE, worst-underprediction, worst-overprediction and standard-budget checks. Error counts also do not worsen at any integer cap from 1 through 2,048, checked separately per subgroup and cap. Some individual errors increase, so this is not a claim that every circuit improves.

The two evaluation multipliers improve from predictions 1344.1207 and 1318.8039 to 1329.6523 and 1324.7510, against measured counts 1329 and 1333. Their combined false-acceptance circuit–budget pairs fall from 14 to 8; false-rejection pairs fall from 16 to 1. Repeated caps are sensitivity analysis, not independent samples or calibrated risk estimates.

This is a consumed-data development checkpoint, **not fresh validation or production promotion**. No new labels were measured and no other fits were run. The next step is to freeze a novel multiplier validation cohort and both prediction sets before synthesis. Include operand mixing and constant multiplication, and assess both accuracy and budget mistakes near measured areas.

`plan.json` pins inputs and implementation; `models.joblib` stores the challenger; `outcome.json` retains all reference/candidate responses and subgroup checks. Three tests cover inclusive budget boundaries, frozen training/components, and saved gate replay. The driver refuses to overwrite existing records.
