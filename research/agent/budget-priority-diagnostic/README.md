# Boundary-focused measurement priority

Selecting the four predictions nearest caps32/64/128 catches more QOI budget errors than structural-support selection, but leaves four cap64 false acceptances and does not consistently capture more area error than random sampling's expectation.

| Sample | Boundary: existing error captured | Support: existing error captured | Uniform expected capture |
|---|---:|---:|---:|
| QOI | 3.65333 | 2.60333 | 6.99418 |
| jsmn | 5.72667 | 7.16333 | 8.86844 |
| heatshrink | 1.98333 | 0.04333 | 0.63910 |

All entries sum absolute packed-cell errors in selected circuits; they do not measure improvement after training. Four selections per application, with no fits or new measurements.

On QOI, boundary selection catches2/2 cap32 false acceptances and1/5 cap64 false acceptances; support selection catches0/2 and1/5 respectively. Four cap64 mistakes remain. Uniform size4 selection has expected catches0.157 and0.392 at those caps. Two selected QOI formulas are operand-order variants, so the raw circuit counts should not be interpreted as independent evidence. jsmn and heatshrink have no observed budget mistakes in these samples; those cases cannot demonstrate error-detection sensitivity.

`budget_priority.select` accepts only formulas and finite nonnegative predictions. It sorts by absolute distance to the nearest declared cap, then SHA256 to resolve ties. It is a deterministic measurement-priority heuristic, not calibrated uncertainty, automatic feasibility certification, an execution scheduler or a retraining policy. Unselected outputs remain unverified.

Four tests verify order invariance, rejection of measured-label input, finite/valid bounds and explicit retention of unselected errors. `outcome.json` retains selections, all remaining budget mistakes, expected random counts and source hashes. This is retrospective consumed-application evidence, not an independent experiment.

Research decision: keep budget-decision checking and mean-error acquisition as separate endpoints. Boundary priority merits a fresh bounded measurement study, but cannot replace a random comparator or justify a claim that the model itself improved. Do not tune a safety margin from this replay.
